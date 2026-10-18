"""Stage 8, Parcels: every industrial parcel in the region, from the snapshot (D1).

OpenStreetMap often maps one estate as many touching plots, so touching and
overlapping shapes are merged into one parcel. Merged parcels smaller than the
recipe's floor are slivers and are dropped. A parcel overlapping a named
company project (precedents.csv) is removed: named projects are context, never
candidates (docs/project.md §3).
"""

import csv
import hashlib

from onboarding import geo
from onboarding.adapters import osm_extract
from onboarding.stages.base import StageContext, StageResult

KEEP = ["name", "landuse", "operator", "industrial"]
FILE = "parcels.geojson"


def parcel_id(refs: list[str], centre_m: tuple[float, float]) -> str:
    """The same members in the same place give the same id in every build.

    The place is needed because one mapped shape can have several separate
    pieces, each its own parcel with the same members.
    """
    where = f"{round(centre_m[0] / 100)},{round(centre_m[1] / 100)}"  # to 100 m
    return "p-" + hashlib.sha1(("|".join(sorted(refs)) + "@" + where).encode("utf-8")).hexdigest()[:10]


def fingerprint(ctx: StageContext) -> dict:
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    return {
        "stage": "s08-v2",
        "recipe": ctx.recipe().section("parcels").model_dump(),
        "snapshot": snapshot.sha256 if snapshot else None,
        "boundary": geo.file_sha256(ctx.draft_dir / "boundary.geojson"),
        "districts": geo.file_sha256(ctx.draft_dir / "districts.geojson"),
        "precedents": geo.file_sha256(ctx.pack_dir / "precedents.csv"),
        "precedents_found": geo.file_sha256(ctx.draft_dir / "precedents.draft.csv"),
    }


def merge(plots: list[dict], crs_m: str, min_area_ha: float) -> tuple[list[dict], int]:
    """Touching or overlapping plots become one parcel. Returns (parcels, slivers dropped).

    Each plot is {"ref", "name", "url", "geometry" (degrees)}. Geometry work is in metres.
    """
    import shapely
    from shapely.strtree import STRtree

    metric = [geo.to_metres(p["geometry"], crs_m).buffer(0) for p in plots]
    union = shapely.union_all(metric)
    pieces = list(getattr(union, "geoms", [union]))
    tree = STRtree(metric)
    parcels, slivers = [], 0
    for piece in pieces:
        area_ha = piece.area / 10_000
        if area_ha < min_area_ha:
            slivers += 1
            continue
        members = [plots[i] for i in tree.query(piece, predicate="intersects")]
        largest = max(members, key=lambda m: geo.to_metres(m["geometry"], crs_m).area)
        named = sorted((m for m in members if m["name"]), key=lambda m: -geo.to_metres(m["geometry"], crs_m).area)
        refs = sorted(m["ref"] for m in members)
        centre = piece.representative_point()
        parcels.append({
            "id": parcel_id(refs, (centre.x, centre.y)),
            "geometry_m": piece.simplify(2, preserve_topology=True),
            "area_ha": round(area_ha, 1),
            "estate": named[0]["name"] if named else None,
            "names": sorted({m["name"] for m in named}),
            "osm_ids": refs,
            "source_url": largest["url"],
        })
    return parcels, slivers


def run(ctx: StageContext) -> StageResult:
    from shapely.geometry import Point
    from shapely.prepared import prep
    from shapely.strtree import STRtree

    source = ctx.recipe().section("parcels")
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    if snapshot is None:
        raise FileNotFoundError("No OpenStreetMap snapshot: run stage 2 first")
    outline = geo.region_outline(ctx.draft_dir)
    crs_m = geo.region_crs(outline)
    inside = prep(outline)

    ctx.emit("progress", "Copying industrial land out of the snapshot (reused if already copied)")
    path = osm_extract.tagged_extract(snapshot, ctx.work_dir / "osm", "industrial", source.tags)
    plots = [
        {"ref": f.ref, "name": f.tags.get("name"), "url": f.source_url, "geometry": f.geometry}
        for f in osm_extract.tagged_features(path, source.tags, KEEP)
        if inside.intersects(f.geometry)
    ]
    ctx.emit("progress", f"{len(plots):,} industrial shapes inside the outline; merging touching plots")
    parcels, slivers = merge(plots, crs_m, source.min_area_ha)

    removed = _remove_precedents(ctx, parcels, crs_m)

    districts = geo.read_collection(ctx.draft_dir / "districts.geojson")
    district_tree = STRtree([d["geometry"] for d in districts])
    features = []
    for parcel in parcels:
        shape_deg = geo.to_degrees(parcel.pop("geometry_m"), crs_m)
        centre = shape_deg.representative_point()
        hits = district_tree.query(centre, predicate="intersects")
        parcel["district"] = districts[hits[0]]["properties"]["name"] if len(hits) else None
        parcel["lat"], parcel["lon"] = round(centre.y, 6), round(centre.x, 6)
        features.append({"properties": parcel, "geometry": shape_deg})
    features.sort(key=lambda f: f["properties"]["id"])

    out = geo.write_collection(
        ctx.draft_dir / FILE, features,
        osm_data_until=snapshot.data_until, licence=geo.LICENCE, min_area_ha=source.min_area_ha,
    )
    sizes = sorted(f["properties"]["area_ha"] for f in features)
    no_district = sum(1 for f in features if not f["properties"]["district"])
    ctx.emit("output", f"Wrote {FILE}: {len(features):,} parcels ({out.stat().st_size / 1e6:.1f} MB)")
    return StageResult(
        result=f"{len(features):,} parcels of {source.min_area_ha:g} ha or more, from {len(plots):,} mapped shapes",
        outputs=[out],
        facts={
            "counts": {
                "mapped_shapes": len(plots),
                "parcels": len(features),
                "slivers_dropped": slivers,
                "removed_for_named_projects": removed,
                "without_district": no_district,
            },
            "area_ha": _distribution(sizes),
            "by_district": _by_district(features),
        },
    )


def _remove_precedents(ctx: StageContext, parcels: list[dict], crs_m: str) -> int:
    """Drop parcels containing a named company project (lat, lon, name): approved ones, and the collector's drafts.

    Using the drafts too is the safe direction: it can only remove a candidate, never add one.
    """
    from shapely.geometry import Point

    paths = [p for p in (ctx.pack_dir / "precedents.csv", ctx.draft_dir / "precedents.draft.csv") if p.exists()]
    if not paths:
        ctx.emit(
            "warning",
            "No precedents yet (stage 7 collects them), so no parcel was removed for a named company project",
            level="headline",
        )
        return 0
    points = []
    for path in paths:
        with path.open(encoding="utf-8") as f:
            points += [geo.to_metres(Point(float(r["lon"]), float(r["lat"])), crs_m) for r in csv.DictReader(f)]
    before = len(parcels)
    parcels[:] = [p for p in parcels if not any(p["geometry_m"].buffer(50).contains(pt) for pt in points)]
    return before - len(parcels)


def _distribution(sizes: list[float]) -> dict:
    if not sizes:
        return {}
    pick = lambda q: sizes[min(len(sizes) - 1, int(q * len(sizes)))]
    return {
        "smallest": sizes[0], "median": pick(0.5), "p90": pick(0.9), "largest": sizes[-1],
        "at_least_40_ha": sum(1 for s in sizes if s >= 40),
        "at_least_100_ha": sum(1 for s in sizes if s >= 100),
    }


def _by_district(features: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for f in features:
        name = f["properties"]["district"] or "(none)"
        counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1])[:12])
