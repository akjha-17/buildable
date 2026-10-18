"""Stage 2, Boundary and OpenStreetMap snapshot.

Takes one snapshot of OpenStreetMap for the region (every later OpenStreetMap
stage reads the same file), then cuts the region's outline and its districts
out of it. Checks before anything is written: the outline is the relation the
recipe names, it is a valid polygon, it contains the camera point, and it lies
inside the extract's own outline, which is how we know the extract covers the
whole region.
"""

import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from onboarding import geo
from onboarding.adapters import osm_extract
from onboarding.stages.base import StageContext, StageResult

LICENCE = "© OpenStreetMap contributors, ODbL"
EARTH_RADIUS_KM = 6371.0088


def fingerprint(ctx: StageContext) -> dict:
    snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
    region = ctx.region_config()
    recipe = ctx.recipe()
    return {
        "stage": "s02-v1",  # bump when this file's logic changes
        "osm": recipe.osm.model_dump(),
        "boundary": recipe.boundary.model_dump(),
        "camera": region.camera.model_dump(),
        "snapshot": snapshot.sha256 if snapshot else None,
    }


def run(ctx: StageContext) -> StageResult:
    from shapely.geometry import Point

    recipe = ctx.recipe()
    region = ctx.region_config()
    osm_dir = ctx.work_dir / "osm"

    snapshot = _snapshot(ctx, recipe.osm.url, osm_dir)
    pbf = osm_dir / snapshot.file

    wanted = recipe.boundary
    # A recipe drafted from a place name leaves the district level open: try the next few levels down.
    district_levels = [wanted.district_admin_level] if wanted.district_admin_level else list(range(wanted.admin_level + 1, wanted.admin_level + 5))
    levels = {wanted.admin_level, *district_levels}
    admin_pbf = osm_dir / "admin.osm.pbf"
    ctx.emit(
        "progress",
        f"Copying administrative boundaries out of {snapshot.file} "
        f"({snapshot.bytes / 1e6:,.0f} MB to read through; the slow step)",
    )
    copied = osm_extract.extract_admin(pbf, admin_pbf, levels)
    ctx.emit(
        "progress",
        f"{copied:,} boundary relations copied to admin.osm.pbf "
        f"({admin_pbf.stat().st_size / 1e6:.0f} MB); joining their border lines into polygons",
    )
    state, by_level = None, {level: [] for level in district_levels}
    for area in osm_extract.admin_areas(admin_pbf, levels):
        if area.osm_id == wanted.relation:
            state = area
        elif area.admin_level in by_level:
            by_level[area.admin_level].append(area)

    if state is None:
        raise ValueError(_why_no_outline(admin_pbf, wanted.relation, snapshot.file))
    if wanted.name not in (state.name, state.name_en):
        raise ValueError(f"Relation {wanted.relation} is '{state.label}', but the recipe expects '{wanted.name}'")
    outline = state.geometry
    if not outline.is_valid or outline.is_empty:
        raise ValueError(f"The boundary of {state.label} is not a valid polygon")
    camera = Point(region.camera.lon, region.camera.lat)
    if not outline.contains(camera):
        raise ValueError(f"The camera point {region.camera.lat}, {region.camera.lon} is outside {state.label}")

    zone = _zone_check(ctx, recipe.osm.url, outline)

    # A district belongs to the region when a point inside it is inside the outline. The district level is
    # the recipe's, or the first level below the region's that splits it into two or more areas.
    districts, district_level = [], None
    for level in district_levels:
        inside = sorted((d for d in by_level[level] if outline.contains(d.geometry.representative_point())), key=lambda d: d.label)
        if len(inside) >= 2 or wanted.district_admin_level:
            districts, district_level = inside, level
            break
    area_km2 = round(_area_km2(outline))
    west, south, east, north = (round(v, 4) for v in outline.bounds)
    ctx.emit(
        "progress",
        f"Outline of {state.label}: {area_km2:,} km², {len(districts)} districts inside it",
        level="headline",
        osm_relation=state.osm_id,
    )
    _compare(ctx, "Area in km²", wanted.expected_area_km2, area_km2, tolerance=0.03)
    _compare(ctx, "Districts", wanted.expected_districts, len(districts), tolerance=0)

    ctx.draft_dir.mkdir(parents=True, exist_ok=True)
    provenance = {"osm_snapshot": snapshot.file, "osm_data_until": snapshot.data_until, "licence": LICENCE}
    boundary_path = _write_geojson(ctx.draft_dir / "boundary.geojson", [state], provenance)
    districts_path = _write_geojson(ctx.draft_dir / "districts.geojson", districts, provenance)
    for path in (boundary_path, districts_path):
        ctx.emit("output", f"Wrote {path.name} ({path.stat().st_size / 1e6:.1f} MB)", file=path.name)

    return StageResult(
        result=f"{state.label}: {area_km2:,} km², {len(districts)} districts · OpenStreetMap to {_day(snapshot.data_until)}",
        outputs=[boundary_path, districts_path],
        facts={
            "snapshot": asdict(snapshot),
            "boundary": {
                "name": state.label,
                "osm_relation": state.osm_id,
                "source_url": state.source_url,
                "area_km2": area_km2,
                "vertices": _vertices(outline),
                "bbox": {"south": south, "west": west, "north": north, "east": east},
                "crs_m": geo.utm_epsg(outline.centroid.x, outline.centroid.y),
            },
            "districts": {"count": len(districts), "admin_level": district_level, "names": [d.label for d in districts]},
            "extract_covers_region": zone,
        },
    )


def _snapshot(ctx: StageContext, url: str, osm_dir: Path) -> osm_extract.Snapshot:
    snapshot = osm_extract.load_snapshot(osm_dir)
    if snapshot and snapshot.url == url and not ctx.options.get("refresh_osm"):
        ctx.emit(
            "progress",
            f"Using the snapshot already downloaded: {snapshot.file}, data to {_day(snapshot.data_until)}",
            level="headline",
            sha256=snapshot.sha256,
        )
        return snapshot

    ctx.emit("progress", f"Downloading {url}")
    last = {"at": 0.0}

    def on_progress(done: int, total: int) -> None:
        if time.monotonic() - last["at"] >= 2 or done == total:
            last["at"] = time.monotonic()
            share = f" ({done / total:.0%})" if total else ""
            ctx.emit("progress", f"Downloaded {done / 1e6:.0f} of {total / 1e6:.0f} MB{share}", done=done, total=total)

    snapshot = osm_extract.download_snapshot(url, osm_dir, on_progress)
    ctx.emit(
        "progress",
        f"Snapshot {snapshot.file}: {snapshot.bytes / 1e6:.0f} MB, data to {_day(snapshot.data_until)}",
        level="headline",
        sha256=snapshot.sha256,
        resolved_url=snapshot.resolved_url,
    )
    return snapshot


def _why_no_outline(admin_pbf: Path, relation: int, extract: str) -> str:
    found = osm_extract.missing_member_ways(admin_pbf, relation)
    if found is None:
        return f"Relation {relation} is not in {extract}. Check the id in the recipe."
    total, missing = found
    if missing:
        listed = ", ".join(f"w{ref}" for ref in missing[:5])
        return (
            f"The outline can't be closed. {extract} lacks {len(missing)} of the {total} border lines "
            f"of relation {relation} ({listed}): the extract cuts the region's border. "
            "The recipe needs an extract that contains the whole region."
        )
    return f"Relation {relation} has all {total} border lines in {extract}, but they do not form a closed ring."


def _zone_check(ctx: StageContext, extract_url: str, outline: Any) -> dict:
    """Does the extract cover the whole region? Compare with the extract's published outline."""
    poly_url = osm_extract.zone_outline_url(extract_url)
    if poly_url is None:
        ctx.emit("warning", "This extract publishes no outline, so coverage of the region is unchecked", level="headline")
        return {"checked": False}
    zone = osm_extract.parse_poly(osm_extract.fetch_text(poly_url))
    inside = outline.intersection(zone).area / outline.area
    if inside < 0.999:
        raise ValueError(
            f"Only {inside:.1%} of the region lies inside the extract ({poly_url}). "
            "Use the recipe's fallback_url, which covers a larger area."
        )
    ctx.emit("progress", f"The extract covers the region: {inside:.2%} of the outline is inside it", outline_url=poly_url)
    return {"checked": True, "inside_fraction": round(inside, 5), "outline_url": poly_url}


def _compare(ctx: StageContext, name: str, expected: float | None, found: float, tolerance: float) -> None:
    """A known answer from the recipe. A mismatch is reported, not fatal: OpenStreetMap may be right."""
    if expected is None:
        return
    line = f"{name}: found {found:,.0f}, the recipe expects {expected:,.0f}"
    if abs(found - expected) > tolerance * expected:
        ctx.emit("warning", line, level="headline")
    else:
        ctx.emit("progress", line)


def _write_geojson(path: Path, areas: list[osm_extract.AdminArea], provenance: dict) -> Path:
    from shapely.geometry import mapping

    features = [
        {
            "type": "Feature",
            "properties": {
                "name": a.label,
                "name_local": a.name,
                "admin_level": a.admin_level,
                "osm_id": f"r{a.osm_id}",
                "source_url": a.source_url,
            },
            "geometry": _rounded(mapping(a.geometry)),
        }
        for a in areas
    ]
    collection = {"type": "FeatureCollection", **provenance, "features": features}
    path.write_text(json.dumps(collection, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path


def _rounded(value: Any) -> Any:
    # 6 decimals of a degree is about 0.1 m: finer than the data, and a third of the file size.
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, (list, tuple)):
        return [_rounded(v) for v in value]
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    return value


def _area_km2(geometry: Any) -> float:
    """Area on a sphere, through an equal-area projection (x = longitude, y = sin latitude)."""
    import numpy as np
    import shapely

    def project(coords):
        lon, lat = np.radians(coords[:, 0]), np.radians(coords[:, 1])
        return np.column_stack([lon * EARTH_RADIUS_KM, np.sin(lat) * EARTH_RADIUS_KM])

    return shapely.transform(geometry, project).area


def _vertices(geometry: Any) -> int:
    polygons = getattr(geometry, "geoms", [geometry])
    return sum(len(p.exterior.coords) + sum(len(r.coords) for r in p.interiors) for p in polygons)


def _day(timestamp: str | None) -> str:
    return timestamp[:10] if timestamp else "an unknown date"
