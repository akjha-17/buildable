"""Stage 6, Grid: existing 220 and 400 kV substations from the snapshot.

Distance to the nearest extra-high-voltage substation, and how many are within
10 km, answer "can it get power" (question 4). Capacity is never claimed: it is
not public, so every dossier lists it as open diligence.
"""

import csv
import re

from onboarding import geo
from onboarding.adapters import osm_extract
from onboarding.stages.base import StageContext, StageResult

TAGS = [("power", "substation")]
KEEP = ["name", "voltage", "operator", "substation"]
FILE = "substations.csv"


def voltages_kv(tag: str | None) -> list[int]:
    """'400000;220000;33000' -> [400, 220, 33]. Values under 1,000 are taken as already in kV."""
    values = []
    for part in re.split(r"[;,/]", tag or ""):
        digits = re.sub(r"\D", "", part)
        if digits:
            volts = int(digits)
            values.append(volts if volts < 1000 else volts // 1000)
    return sorted(set(values), reverse=True)


def fingerprint(ctx: StageContext) -> dict:
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    return {
        "stage": "s06-v1",
        "recipe": ctx.recipe().section("substations").model_dump(),
        "snapshot": snapshot.sha256 if snapshot else None,
        "boundary": geo.file_sha256(ctx.draft_dir / "boundary.geojson"),
    }


def run(ctx: StageContext) -> StageResult:
    from shapely.prepared import prep

    source = ctx.recipe().section("substations")
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    if snapshot is None:
        raise FileNotFoundError("No OpenStreetMap snapshot: run stage 2 first")
    outline = geo.region_outline(ctx.draft_dir)
    near = prep(outline.buffer(geo.km_to_degrees(source.margin_km)))
    inside = prep(outline)

    ctx.emit("progress", "Copying substations out of the snapshot (reused if already copied)")
    path = osm_extract.tagged_extract(snapshot, ctx.work_dir / "osm", "substations", TAGS, nodes=True)
    rows, untagged, lower = [], 0, 0
    for feature in osm_extract.tagged_features(path, TAGS, KEEP, points=True):
        point = feature.geometry if feature.osm_type == "node" else feature.geometry.representative_point()
        if not near.intersects(point):
            continue
        kv = voltages_kv(feature.tags.get("voltage"))
        if not kv:
            untagged += inside.intersects(point)
            continue
        if kv[0] < source.min_voltage_kv:
            lower += inside.intersects(point)
            continue
        rows.append({
            "id": feature.ref,
            "name": feature.tags.get("name") or "",
            "voltage_kv": kv[0],
            "voltages_kv": ";".join(map(str, kv)),
            "operator": feature.tags.get("operator") or "",
            "lat": round(point.y, 6),
            "lon": round(point.x, 6),
            "located_by": "mapped point" if feature.osm_type == "node" else "centre of the mapped area",
            "in_region": inside.intersects(point),
            "source_url": feature.source_url,
        })
    rows.sort(key=lambda r: r["id"])

    ctx.draft_dir.mkdir(parents=True, exist_ok=True)
    out = ctx.draft_dir / FILE
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["id"])
        writer.writeheader()
        writer.writerows(rows)

    in_region = [r for r in rows if r["in_region"]]
    by_400 = sum(1 for r in in_region if r["voltage_kv"] >= 400)
    if untagged:
        ctx.emit(
            "warning",
            f"{untagged} substations inside the outline have no voltage tag, so they are not counted. "
            "Cross-check against the state transmission plan.",
            level="headline",
        )
    return StageResult(
        result=f"{len(in_region)} substations of {source.min_voltage_kv:.0f} kV and above inside the outline "
        f"({by_400} at 400 kV+), {len(rows) - len(in_region)} more just across the border",
        outputs=[out],
        facts={
            "counts": {
                "ehv_inside_outline": len(in_region),
                "of_which_400kv_plus": by_400,
                "ehv_within_margin_outside": len(rows) - len(in_region),
                "no_voltage_tag_inside": untagged,
                "below_threshold_inside": lower,
            },
            "caveat": "Locations from OpenStreetMap; capacity is never claimed. Confirm connection with the transmission utility.",
        },
    )
