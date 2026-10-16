"""Stages 4 and 5: protected areas and eco-sensitive zones.

Stage 4 takes national parks and sanctuaries from the snapshot (public WDPA
omits India's national protected areas) and international designations from
WDPA in Earth Engine. Stage 5 takes eco-sensitive zones from the same snapshot,
used as mapped: they are not checked against the gazette notices (D37).

What counts is decided by one deterministic tag rule, the same one the 21 Sep
Overpass script used, so the two builds can be compared.
"""

import json
import re
from datetime import date

from onboarding import geo
from onboarding.adapters import earth_engine, osm_extract
from onboarding.stages.base import StageContext, StageResult

KEEP = ["name", "name:en", "boundary", "protect_class", "protection_title", "leisure"]
REFERENCE = "protected_areas.geojson"  # the 21 Sep Overpass build, for the parity check
ZONES_FILE = "esz/osm_esz_unverified.geojson"
REAL_STATUSES = ["Designated", "Inscribed", "Established"]

ESZ_NAME = re.compile(r"\bESZ\b|eco[- ]?sensitive", re.IGNORECASE)
PA_NAME = re.compile(
    r"\b(WLS|wildlife sanctuary|bird sanctuary|sanctuary|national ?park|tiger reserve)\b",
    re.IGNORECASE,
)


def classify(tags: dict) -> str | None:
    """'protected_area', 'esz', or None (ignored)."""
    name = tags.get("name", "")
    title = tags.get("protection_title", "")
    if ESZ_NAME.search(name) or ESZ_NAME.search(title):
        return "esz"
    if "corridor" in name.lower():
        return None  # corridors are not notified protected areas
    if tags.get("boundary") == "national_park":
        return "protected_area"
    if tags.get("protect_class") in {"1", "2", "4"} and name:  # IUCN Ia, II, IV
        return "protected_area"
    if PA_NAME.search(name):
        return "protected_area"
    return None  # unnamed shapes, parks, zoos, heritage sites, catchments, reserved forests


def category(tags: dict) -> str:
    name = tags.get("name", "").lower()
    if "tiger reserve" in name:
        return "tiger reserve"
    if tags.get("boundary") == "national_park" or "national park" in name:
        return "national park"
    return "wildlife sanctuary"


def fingerprint(ctx: StageContext) -> dict:
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    return {
        "stage": "s04-v1",
        "recipe": ctx.recipe().section("protected_areas").model_dump(),
        "snapshot": snapshot.sha256 if snapshot else None,
        "boundary": geo.file_sha256(ctx.draft_dir / "boundary.geojson"),
    }


def _classified(ctx: StageContext) -> tuple[dict[str, list], list[str]]:
    """OpenStreetMap shapes near the region, sorted into protected areas and zones."""
    from shapely.prepared import prep

    source = ctx.recipe().section("protected_areas")
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    if snapshot is None:
        raise FileNotFoundError("No OpenStreetMap snapshot: run stage 2 first")
    outline = geo.region_outline(ctx.draft_dir)
    near = prep(outline.buffer(geo.km_to_degrees(source.margin_km)))
    inside = prep(outline)

    ctx.emit("progress", "Copying park, sanctuary and reserve shapes out of the snapshot (reused if already copied)")
    path = osm_extract.tagged_extract(snapshot, ctx.work_dir / "osm", "protected", source.tags)
    found: dict[str, list] = {"protected_area": [], "esz": []}
    ignored = []
    for feature in osm_extract.tagged_features(path, source.tags, KEEP):
        if not near.intersects(feature.geometry):
            continue
        kind = classify(feature.tags)
        if kind is None:
            ignored.append(feature.tags.get("name") or f"unnamed {feature.ref}")
            continue
        found[kind].append({
            "properties": {
                "name": feature.tags.get("name"),
                "category": category(feature.tags) if kind == "protected_area" else "eco-sensitive zone",
                "source": "OpenStreetMap",
                "source_url": feature.source_url,
                "osm_id": feature.ref,
                "osm_data_as_of": snapshot.data_until,
                "in_region": inside.intersects(feature.geometry),
                "licence": geo.LICENCE,
            },
            # Repair self-intersections; simplify to about 5 m.
            "geometry": feature.geometry.buffer(0).simplify(0.00005),
        })
    for features in found.values():
        features.sort(key=lambda f: f["properties"]["name"] or "")
    return found, sorted(ignored)


def run(ctx: StageContext) -> StageResult:
    source = ctx.recipe().section("protected_areas")
    found, ignored = _classified(ctx)
    parks = found["protected_area"]
    ctx.emit("progress", f"{len(parks)} parks and sanctuaries from OpenStreetMap; {len(ignored)} shapes ignored by the tag rule")

    international = _wdpa_international(ctx, source.wdpa_designations)
    parity = _parity(ctx, parks)
    ctx.emit(
        "progress",
        f"Compared with the 21 Sep build: {parity['kept']} of {parity['reference']} kept, "
        f"{len(parity['added'])} added, {len(parity['removed'])} gone",
        level="headline",
        **parity,
    )

    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    path = geo.write_collection(
        ctx.draft_dir / REFERENCE,
        parks + international,
        osm_data_until=snapshot.data_until,
        licence=f"OpenStreetMap shapes: {geo.LICENCE}. WDPA shapes: non-commercial use only.",
        caveat="Screening grade. Volunteer-mapped shapes; verify any hit with the forest department.",
    )
    in_region = sum(1 for f in parks if f["properties"]["in_region"])
    return StageResult(
        result=f"{len(parks)} parks and sanctuaries ({in_region} inside the outline) + {len(international)} international designations",
        outputs=[path],
        facts={
            "counts": {
                "osm_parks_and_sanctuaries": len(parks),
                "inside_outline": in_region,
                "wdpa_international": len(international),
                "ignored_by_tag_rule": len(ignored),
            },
            "parity_with_21_sep": {k: v for k, v in parity.items() if k != "reference_file"},
            "ignored_names": ignored[:60],
        },
    )


def _wdpa_international(ctx: StageContext, designations: list[str]) -> list[dict]:
    """Ramsar, World Heritage and Biosphere polygons from WDPA: few, so they are downloaded whole."""
    if not designations:
        return []
    import ee

    earth_engine.init()
    outline = geo.region_outline(ctx.draft_dir)
    collection = (
        ee.FeatureCollection(ctx.recipe().section("earth_engine").wdpa)
        .filterBounds(earth_engine.geometry(outline.simplify(0.02)))
        .filter(ee.Filter.inList("DESIG_ENG", designations))
        .filter(ee.Filter.inList("STATUS", REAL_STATUSES))
        .map(lambda f: f.simplify(maxError=10))
    )
    rows, seconds, cached = earth_engine.cached_info(
        ctx.work_dir, {"wdpa": designations, "outline": geo.file_sha256(ctx.draft_dir / "boundary.geojson")},
        lambda: collection.getInfo()["features"],
    )
    ctx.emit("progress", f"Earth Engine · WDPA international designations: {len(rows)} polygons "
             f"({'from cache' if cached else f'{seconds:.1f} s'})", level="headline")
    from shapely.geometry import shape

    out = []
    for row in rows:
        p = row["properties"]
        out.append({
            "properties": {
                "name": p.get("NAME"),
                "category": p.get("DESIG_ENG"),
                "source": "WDPA (public)",
                "source_url": f"https://www.protectedplanet.net/{p['WDPAID']}" if p.get("WDPAID") else None,
                "status": p.get("STATUS"),
                "status_year": p.get("STATUS_YR"),
                "in_region": True,
            },
            "geometry": shape(row["geometry"]).buffer(0),
        })
    return out


def _parity(ctx: StageContext, parks: list[dict]) -> dict:
    """Which of the 21 Sep Overpass build's areas this build still has (pack-build.md §2.4)."""
    reference = ctx.pack_dir / REFERENCE
    if not reference.exists():
        return {"reference": 0, "kept": 0, "added": [], "removed": []}
    old = json.loads(reference.read_text(encoding="utf-8"))["features"]
    old_urls = {f["properties"]["source_url"]: f["properties"]["name"] for f in old if f["properties"].get("source") == "OpenStreetMap"}
    new_urls = {f["properties"]["source_url"]: f["properties"]["name"] for f in parks}
    return {
        "reference": len(old_urls),
        "kept": len(old_urls.keys() & new_urls.keys()),
        "added": sorted(new_urls[u] or u for u in new_urls.keys() - old_urls.keys()),
        "removed": sorted(old_urls[u] or u for u in old_urls.keys() - new_urls.keys()),
    }


def zones_fingerprint(ctx: StageContext) -> dict:
    return {**fingerprint(ctx), "stage": "s05-v1"}


def run_zones(ctx: StageContext) -> StageResult:
    found, _ = _classified(ctx)
    zones = found["esz"]
    for zone in zones:
        zone["properties"]["checked_against_gazette"] = False
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    path = geo.write_collection(
        ctx.draft_dir / ZONES_FILE,
        zones,
        osm_data_until=snapshot.data_until,
        licence=geo.LICENCE,
        caveat="From OpenStreetMap, not checked against the gazette notices (D37). Some shapes may follow a draft.",
        built=date.today().isoformat(),
    )
    proposed = sum(1 for z in zones if "proposed" in (z["properties"]["name"] or "").lower())
    if proposed:
        ctx.emit("warning", f"{proposed} of {len(zones)} zone shapes are named 'Proposed'; they are used as mapped", level="headline")
    return StageResult(
        result=f"{len(zones)} eco-sensitive zones from OpenStreetMap, used as mapped",
        outputs=[path],
        facts={"zones": {"count": len(zones), "named_proposed": proposed, "names": [z["properties"]["name"] for z in zones]}},
    )
