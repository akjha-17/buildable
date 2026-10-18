"""Stage 10, Map layers: hexagons for the map, cut from the same data as the parcel facts.

One H3 grid covers the region (resolution 6 by default: cells of about 36 km²).
Each layer holds a few numbers per cell, so the map can switch layers, and
today and 2050, without asking anyone:

- water: Aqueduct's water stress today and in 2050, from the same basins the
  parcels use (the basin under the cell's centre);
- heat: days and degree-days a year above each threshold, modelled today and in
  2050, from the same CMIP6 grid the parcels use;
- floods and ruled out: one Earth Engine question per batch of cells, cached. A
  cell's "ruled out" share is the part of it where any hard rule in rules.yaml
  applies (protected areas, zones, mangroves with their buffer, repeated floods),
  computed at the layer's pixel size (100 m): map grade. Each parcel's own rule
  results stay exact (stage 9);
- grid: the substations, and each cell's distance to the nearest one.

No layer adds factors into one colour: that would need weights (docs/project.md §3).
"""

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import yaml

from onboarding import geo, heat
from onboarding.adapters import earth_engine
from onboarding.stages.base import StageContext, StageResult
from onboarding.stages.s09_facts import BASINS_FILE, HEAT_FILE, NO_DATA, _basin_value

LAYERS_DIR = "layers"
PARALLEL = 4
# Aqueduct's water-stress categories, the same for today and the projections.
WATER_CATEGORIES = [
    {"max": 0.1, "label": "Low (<10%)"},
    {"max": 0.2, "label": "Low to medium (10-20%)"},
    {"max": 0.4, "label": "Medium to high (20-40%)"},
    {"max": 0.8, "label": "High (40-80%)"},
    {"max": None, "label": "Extremely high (>80%)"},
]
# rules.yaml facts the ruled-out layer can draw, and the Earth Engine band each one becomes.
RULE_BANDS = {"protected_area_share": "pa", "zone_share": "esz", "mangrove_within_50m": "mangrove", "flood_events": "flood"}


def fingerprint(ctx: StageContext) -> dict:
    names = ["boundary.geojson", "protected_areas.geojson", "esz/osm_esz_unverified.geojson", "substations.csv", BASINS_FILE, HEAT_FILE]
    recipe = ctx.recipe()
    return {
        "stage": "s10-v1",
        "inputs": {n: geo.file_sha256(ctx.draft_dir / n) for n in names},
        "rules": geo.file_sha256(ctx.pack_dir / "rules.yaml"),
        "assumptions": geo.file_sha256(ctx.pack_dir / "assumptions.yaml"),
        "layers": recipe.layers.model_dump(),
        "earth_engine": recipe.section("earth_engine").model_dump(),
    }


def run(ctx: StageContext) -> StageResult:
    import h3
    from shapely.geometry import Point
    from shapely.strtree import STRtree

    recipe = ctx.recipe()
    source, settings = recipe.section("earth_engine"), recipe.layers
    outline = geo.region_outline(ctx.draft_dir)
    crs_m = geo.region_crs(outline)
    cells = sorted(h3.geo_to_cells(outline.__geo_interface__, settings.h3_resolution))
    if not cells:
        raise ValueError(f"No H3 cells of resolution {settings.h3_resolution} fall inside the outline")
    centres = {c: h3.cell_to_latlng(c) for c in cells}  # (lat, lon)
    ctx.emit("progress", f"{len(cells):,} hexagons of resolution {settings.h3_resolution} "
             f"(about {h3.average_hexagon_area(settings.h3_resolution, unit='km^2'):.0f} km² each) cover the outline", level="headline")
    out_dir = ctx.draft_dir / LAYERS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    written, layers = [], []
    built = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    # -- water: the basin under each cell's centre --------------------------------
    basins = geo.read_collection(ctx.draft_dir / BASINS_FILE)
    rows = {k: [b for b in basins if b["properties"]["kind"] == k] for k in ("baseline", "y2050")}
    trees = {k: STRtree([b["geometry"] for b in v]) for k, v in rows.items()}
    water = []
    for c in cells:
        lat, lon = centres[c]
        point = Point(lon, lat)
        today, y2050 = (_basin_value(point, trees[k], rows[k]) for k in ("baseline", "y2050"))
        if today or y2050:
            water.append([c, _round((today or {}).get("value"), 3), _round((y2050 or {}).get("value"), 3)])
    written.append(_write(out_dir, "water", ["h3", "today", "y2050"], water))
    layers.append({
        "id": "water", "label": "Water stress", "question": "water", "kind": "cells",
        "columns": ["today", "y2050"], "periods": {"today": "today", "y2050": "2050"},
        "unit": "withdrawals as a share of available supply", "categories": WATER_CATEGORIES,
        "source": f"WRI Aqueduct 4.0: {source.water_baseline} (bws_raw) and {source.water_future} ({source.water_2050_column}, business as usual)",
        "caveat": "Basin scale: screening only. A basin's value says nothing about one parcel's supply.",
        "cells": len(water),
    })

    # -- heat: the CMIP6 cell under each hexagon's centre ----------------------------
    grid = heat.HeatGrid.load(ctx.draft_dir / HEAT_FILE)
    if grid:
        periods = grid.periods  # "now", then the scenarios
        for t in grid.thresholds:
            columns = [f"{metric}_{period}" for metric in ("days", "dd") for period in periods]
            values = []
            for c in cells:
                lat, lon = centres[c]
                row = [c] + [_round(grid.value(period, f"{metric}_{heat.tag(t)}", lon, lat), 1) for metric in ("days", "dd") for period in periods]
                if any(v is not None for v in row[1:]):
                    values.append(row)
            written.append(_write(out_dir, f"heat_{heat.tag(t)}", ["h3", *columns], values))
        scenarios = [p for p in periods if p != "now"]
        settings_heat = _assumptions(ctx)
        layers.append({
            "id": "heat", "label": "Heat", "question": "water", "kind": "cells",
            "thresholds_c": grid.thresholds, "files": {f"{t:g}": f"heat_{heat.tag(t)}" for t in grid.thresholds},
            "metrics": {"days": grid.data["units"]["days"], "dd": grid.data["units"]["dd"]},
            "periods": {p: grid.data["periods"][p]["label"] for p in periods}, "scenarios": scenarios,
            "default_threshold_c": settings_heat.get("heat_default_threshold_c", 32),
            "default_scenario": settings_heat.get("heat_scenario", "ssp245"),
            "default_metric": "days",
            "compared": bool(settings_heat.get("heat_compared", False)),
            "columns_pattern": "<metric>_<period>",
            "source": f"{grid.data['dataset']}: {len(grid.data['models'])} models ({', '.join(grid.data['models'])}), "
                      f"median across models; 0.25° cells (about 27 km)",
            "caveat": "Modelled climate, not station records: 'today' is the models' 1995-2014, not a measurement. "
                      "Shown, not compared: heat never rules a site out or ranks it. 2050 uses ssp245, the nearer "
                      "match to Aqueduct's business as usual (Earth Engine has no ssp370); ssp585 is kept as an alternative.",
            "cells": len(cells),
        })
    else:
        ctx.emit("warning", "No heat grid (stage 9a): the heat layer is left out", level="headline")

    # -- floods and ruled out: Earth Engine, a batch of cells at a time -------------
    rules = _rules(ctx)
    question = _ruled_out_question(ctx, source, settings, rules)
    batches = [cells[i:i + settings.chunk] for i in range(0, len(cells), settings.chunk)]
    stats = {"calls": 0, "from_cache": 0, "seconds": 0.0}
    answers: dict[str, dict] = {}

    def one(batch):
        key = {"q": "layer_cells", "v": 1, "cells": batch, "res": settings.h3_resolution, "scale": settings.scale_m,
               "rules": question["key"], "datasets": [source.floods, source.land_cover]}
        return earth_engine.cached_info(ctx.work_dir, key, lambda: question["ask"](batch))

    with ThreadPoolExecutor(PARALLEL) as pool:
        for i, (rows_, seconds, cached) in enumerate(pool.map(one, batches), start=1):
            stats["calls"] += 1
            stats["from_cache"] += cached
            stats["seconds"] = round(stats["seconds"] + seconds, 1)
            answers.update(rows_)
            ctx.emit("progress", f"Earth Engine · layer cells: batch {i} of {len(batches)}"
                     f"{' (cache)' if cached else f' ({seconds:.1f} s)'}", dataset="layer_cells", batch=i, of=len(batches))
    ctx.emit("progress", f"Earth Engine · layer cells: {len(cells):,} cells, {stats['calls']} requests, "
             f"{stats['from_cache']} from cache, {stats['seconds']:.0f} s", level="headline")

    floods = [[c, int(a.get("events_max") or 0), _round(a.get("flood_any_mean"), 3)] for c, a in sorted(answers.items())]
    written.append(_write(out_dir, "floods", ["h3", "events_max", "flooded_share"], floods))
    layers.append({
        "id": "floods", "label": "Floods", "question": "safe", "kind": "cells",
        "columns": ["events_max", "flooded_share"], "unit": "mapped flood events, 2000-2018 (most at any pixel); share of the cell ever flooded",
        "source": f"{source.floods}, permanent water excluded (JRC)",
        "caveat": "Optical satellites: monsoon cloud can hide floods, and short urban flash floods are missed.",
        "cells": len(floods),
    })

    parts = question["parts"]
    ruled = [[c, _round(a.get("any_mean"), 3)] + [_round(a.get(f"{p}_mean"), 3) for p in parts] for c, a in sorted(answers.items())]
    written.append(_write(out_dir, "ruled_out", ["h3", "any", *parts], ruled))
    layers.append({
        "id": "ruled_out", "label": "Ruled out", "question": "allowed", "kind": "cells",
        "columns": ["any", *parts], "unit": "share of the cell where a hard rule applies",
        "rules": question["rules"],
        "source": "The hard rules in rules.yaml at their default thresholds; protected areas and zones from the "
                  f"pack, mangroves from {source.land_cover}, floods from {source.floods}",
        "caveat": f"Map grade ({settings.scale_m:g} m pixels). Each parcel's rule results are computed exactly; "
                  "zone shapes are from OpenStreetMap, not checked against the gazette.",
        "cells": len(ruled),
    })

    # -- grid: substations, and each cell's distance to the nearest ---------------------
    with (ctx.draft_dir / "substations.csv").open(encoding="utf-8") as f:
        stations = list(csv.DictReader(f))
    points = [{"id": s["id"], "name": s["name"], "kv": int(float(s["voltage_kv"])), "lat": float(s["lat"]), "lon": float(s["lon"]),
               "in_region": s.get("in_region") == "True", "source_url": s.get("source_url")} for s in stations]
    stations_m = [geo.to_metres(Point(p["lon"], p["lat"]), crs_m) for p in points]
    tree = STRtree(stations_m) if stations_m else None
    distances = []
    if tree is not None:
        for c in cells:
            lat, lon = centres[c]
            here = geo.to_metres(Point(lon, lat), crs_m)
            index, distance = tree.query_nearest(here, return_distance=True)
            within = len(tree.query(here.buffer(10_000), predicate="intersects"))
            distances.append([c, _round(float(distance[0]) / 1000, 1), within])
    written.append(_write(out_dir, "grid", ["h3", "nearest_km", "within_10km"], distances, points=points))
    layers.append({
        "id": "grid", "label": "Grid", "question": "power", "kind": "cells+points",
        "columns": ["nearest_km", "within_10km"], "unit": "km from the cell's centre to the nearest 220 kV+ substation",
        "points": len(points),
        "source": "OpenStreetMap substations of 220 kV and above (substations.csv)",
        "caveat": "Spare capacity is not public: confirm a connection with the transmission utility. "
                  "Substations with no voltage tag are not counted.",
        "cells": len(distances),
    })

    index = {
        "built": built,
        "resolution": settings.h3_resolution,
        "cells": len(cells),
        "centre": {"lat": outline.centroid.y, "lon": outline.centroid.x},
        "layers": layers,
        "note": "One layer at a time, no combined colour: combining factors would need weights.",
    }
    index_path = out_dir / "index.json"
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    written.append(index_path)
    sizes = sum(p.stat().st_size for p in written) / 1e6
    return StageResult(
        result=f"{len(layers)} layers over {len(cells):,} hexagons ({sizes:.1f} MB): {', '.join(l['label'] for l in layers)}",
        outputs=written,
        facts={"cells": len(cells), "resolution": settings.h3_resolution,
               "earth_engine": {"dataset": "layer cells", "scale_m": settings.scale_m, **stats},
               "layers": [{k: l[k] for k in ("id", "label", "cells")} for l in layers]},
    )


def _assumptions(ctx: StageContext) -> dict:
    path = ctx.pack_dir / "assumptions.yaml"
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


def _round(value, places: int):
    if value is None or (isinstance(value, (int, float)) and value <= NO_DATA + 1):
        return None
    return round(float(value), places)


def _write(folder, name: str, columns: list[str], rows: list, **extra) -> "Path":
    path = folder / f"{name}.json"
    path.write_text(json.dumps({"columns": columns, "rows": rows, **extra}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path


def _rules(ctx: StageContext) -> list[dict]:
    """The hard rules the map can draw. rules.yaml is the region's; without one, none are drawn."""
    path = ctx.pack_dir / "rules.yaml"
    if not path.exists():
        ctx.emit("warning", "No rules.yaml yet: the ruled-out layer draws no rules", level="headline")
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [r for r in data.get("rules", []) if r.get("fact") in RULE_BANDS and not r.get("only_if_brief_sets")]


def _ruled_out_question(ctx: StageContext, source, settings, rules: list[dict]) -> dict:
    """The Earth Engine question for one batch of cells: floods, and the share of each cell each rule rules out."""
    import ee
    import h3

    earth_engine.init()
    protected = _shapes(ctx.draft_dir / "protected_areas.geojson")
    zones = _shapes(ctx.draft_dir / "esz" / "osm_esz_unverified.geojson")
    flood_rule = next((r for r in rules if r["fact"] == "flood_events"), None)
    flood_min = None
    if flood_rule:
        (op, limit), = flood_rule["excludes_if"].items()
        flood_min = limit if op == "at_least" else limit + 1
    parts = [RULE_BANDS[r["fact"]] for r in rules]
    described = [{"rule": r["id"], "label": r["label"], "column": RULE_BANDS[r["fact"]]} for r in rules]
    key = {"rules": described, "flood_min": flood_min, "buffer": source.mangrove_buffer_m,
           "protected": geo.file_sha256(ctx.draft_dir / "protected_areas.geojson"),
           "zones": geo.file_sha256(ctx.draft_dir / "esz" / "osm_esz_unverified.geojson")}

    def ask(batch: list[str]) -> dict:
        fc = ee.FeatureCollection([
            ee.Feature(ee.Geometry.Polygon([[[lng, lat] for lat, lng in h3.cell_to_boundary(c)]]), {"h3": c}) for c in batch
        ])
        floods = ee.ImageCollection(source.floods)
        events = floods.map(lambda i: i.select("flooded").And(i.select("jrc_perm_water").Not())).sum().unmask(0).rename("events")
        bands = {
            "pa": ee.Image(0).paint(protected, 1) if protected else ee.Image(0),
            "esz": ee.Image(0).paint(zones, 1) if zones else ee.Image(0),
            "mangrove": ee.ImageCollection(source.land_cover).first().eq(source.mangrove_class).unmask(0)
                          .focalMax(radius=max(source.mangrove_buffer_m, settings.scale_m), units="meters"),
            "flood": events.gte(flood_min) if flood_min else ee.Image(0),
        }
        chosen = [bands[p].rename(p) for p in parts]
        any_ = ee.Image(0)
        for b in chosen:
            any_ = any_.Or(b)
        image = ee.Image.cat([*chosen, any_.rename("any"), events.gt(0).rename("flood_any"), events])
        reducer = ee.Reducer.mean().combine(ee.Reducer.max(), sharedInputs=True)
        rows = image.reduceRegions(collection=fc, reducer=reducer, scale=settings.scale_m).getInfo()["features"]
        keep = [f"{p}_mean" for p in parts] + ["any_mean", "flood_any_mean", "events_max"]
        return {r["properties"]["h3"]: {k: r["properties"].get(k) for k in keep} for r in rows}

    return {"ask": ask, "key": key, "parts": parts, "rules": described}


def _shapes(path):
    """A pack's polygons as an inline Earth Engine collection, simplified to about 50 m (map grade)."""
    import ee

    if not path.exists():
        return None
    features = [
        ee.Feature(earth_engine.geometry(f["geometry"].simplify(0.0005, preserve_topology=True)))
        for f in geo.read_collection(path) if f["geometry"].geom_type in ("Polygon", "MultiPolygon") and not f["geometry"].is_empty
    ]
    return ee.FeatureCollection(features) if features else None
