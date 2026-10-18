"""Stage 9, Parcel facts: every measured fact a siting run needs, per parcel, with no thresholds (D2).

9a asks Earth Engine, a batch of parcels at a time, for what only it holds:
water-stress basins, flood history, land cover, and WDPA's forest land and other
designations; and once for the region, heat from CMIP6 climate models
(onboarding/heat.py). Answers are cached by what was asked, so a rerun costs nothing.

9b joins in code everything else: protected areas, zones and substations from
the earlier stages, each basin's water stress, distances in metres. The siting
app later applies the rules' thresholds to these raw values, at run time.
"""

import csv
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from onboarding import geo, heat
from onboarding.adapters import earth_engine
from onboarding.stages.base import StageContext, StageResult

EE_FILE = "parcel_ee.json"  # 9a's answers: an intermediate file, not part of the pack
BASINS_FILE = "water_basins.geojson"
HEAT_FILE = "heat_grid.json"  # 0.25° cells: days and degree-days above each threshold, per period
FACTS_FILE = "parcel_facts.json"
FOREST = ["Reserve Forest", "Reserved Forest", "Protected Forest", "Proposed Reserve Forest"]
PARALLEL = 4  # requests in flight at once; well inside Earth Engine's limits


def surfaces_fingerprint(ctx: StageContext) -> dict:
    return {
        "stage": "s09a-v2",
        "recipe": ctx.recipe().section("earth_engine").model_dump(),
        "parcels": geo.file_sha256(ctx.draft_dir / "parcels.geojson"),
        "boundary": geo.file_sha256(ctx.draft_dir / "boundary.geojson"),
        "designations": ctx.recipe().section("protected_areas").wdpa_designations,
    }


def run_surfaces(ctx: StageContext) -> StageResult:
    source = ctx.recipe().section("earth_engine")
    international = ctx.recipe().section("protected_areas").wdpa_designations
    parcels = geo.read_collection(ctx.draft_dir / "parcels.geojson")
    outline = geo.region_outline(ctx.draft_dir)
    usage: dict[str, dict] = {}
    earth_engine.init()  # questions are built as Earth Engine objects even when the answer is cached

    basins = _basins(ctx, source, outline, usage)
    basins_path = geo.write_collection(
        ctx.draft_dir / BASINS_FILE, basins,
        source=f"{source.water_baseline}; {source.water_future}", caveat="Basin scale: screening only.",
    )
    heat_path = _heat(ctx, source, outline, usage)

    batches = [parcels[i : i + source.chunk] for i in range(0, len(parcels), source.chunk)]
    questions = {
        "floods": lambda batch: _floods(source, batch),
        "land_cover": lambda batch: _land_cover(source, batch),
        "wdpa": lambda batch: _wdpa(source, batch, outline, international),
    }
    answers: dict[str, dict] = {p["properties"]["id"]: {} for p in parcels}
    for name, ask in questions.items():
        done = {"batches": 0}
        stats = usage.setdefault(name, {"calls": 0, "from_cache": 0, "seconds": 0.0})

        def one(batch, name=name, ask=ask):
            ids = [p["properties"]["id"] for p in batch]
            key = {"q": name, "v": 1, "recipe": source.model_dump(), "ids": ids, "geom": _batch_hash(batch)}
            if name == "wdpa":
                key["international"] = international
            return earth_engine.cached_info(ctx.work_dir, key, lambda: ask(batch))

        with ThreadPoolExecutor(PARALLEL) as pool:
            for rows, seconds, cached in pool.map(one, batches):
                stats["calls"] += 1
                stats["from_cache"] += cached
                stats["seconds"] = round(stats["seconds"] + seconds, 1)
                for pid, values in rows.items():
                    answers[pid].update(values)
                done["batches"] += 1
                ctx.emit(
                    "progress",
                    f"Earth Engine · {name}: batch {done['batches']} of {len(batches)}"
                    f"{' (cache)' if cached else f' ({seconds:.1f} s)'}",
                    dataset=name, batch=done["batches"], of=len(batches),
                )
        ctx.emit(
            "progress",
            f"Earth Engine · {name}: {len(parcels):,} parcels, {stats['calls']} requests, "
            f"{stats['from_cache']} from cache, {stats['seconds']:.0f} s",
            level="headline",
        )

    ee_path = ctx.draft_dir / EE_FILE
    ee_path.write_text(json.dumps({"parcels": answers}, separators=(",", ":")), encoding="utf-8")
    datasets = {
        "water_basins": {"dataset": f"{source.water_baseline} + {source.water_future}", **usage["water"]},
        "floods": {"dataset": source.floods, "scale_m": 250, **usage["floods"]},
        "land_cover": {"dataset": source.land_cover, "scale_m": 10, **usage["land_cover"]},
        "wdpa": {"dataset": source.wdpa, **usage["wdpa"]},
        "heat": {"dataset": source.heat, "scale_m": 27_830, "models": len(source.heat_models), **usage["heat"]},
    }
    seconds = sum(d["seconds"] for d in datasets.values())
    calls = sum(d["calls"] for d in datasets.values())
    return StageResult(
        result=f"{len(parcels):,} parcels measured in Earth Engine: {calls} requests, {seconds:.0f} s",
        outputs=[basins_path, heat_path, ee_path],
        facts={
            "earth_engine": datasets,
            "note": "Interactive requests report time, not compute units; batch exports would report EECU.",
        },
    )


def _batch_hash(batch: list[dict]) -> str:
    return hashlib.sha256("".join(p["geometry"].wkb_hex for p in batch).encode("ascii")).hexdigest()


def _feature_collection(batch: list[dict]):
    import ee

    return ee.FeatureCollection([
        ee.Feature(earth_engine.geometry(p["geometry"].simplify(0.0001)), {"id": p["properties"]["id"]})
        for p in batch
    ])


def _basins(ctx: StageContext, source, outline, usage: dict) -> list[dict]:
    """Aqueduct's basins over the region. The 2050 dataset uses coarser basins, so both are kept."""
    import ee
    from shapely.geometry import shape

    region = earth_engine.geometry(outline.simplify(0.02))
    plan = {
        "baseline": (source.water_baseline, ["pfaf_id", "bws_raw", "bws_label"]),
        "y2050": (source.water_future, ["pfaf_id", source.water_2050_column, source.water_2050_column[:-1] + "l"]),
    }
    features, stats = [], {"calls": 0, "from_cache": 0, "seconds": 0.0}
    for kind, (dataset, columns) in plan.items():
        collection = ee.FeatureCollection(dataset).filterBounds(region).select(columns).map(lambda f: f.simplify(maxError=200))
        rows, seconds, cached = earth_engine.cached_info(
            ctx.work_dir, {"q": "basins", "dataset": dataset, "columns": columns, "outline": geo.file_sha256(ctx.draft_dir / "boundary.geojson")},
            lambda collection=collection: collection.getInfo()["features"],
        )
        stats["calls"] += 1
        stats["from_cache"] += cached
        stats["seconds"] = round(stats["seconds"] + seconds, 1)
        for row in rows:
            p = row["properties"]
            features.append({
                "properties": {
                    "kind": kind,
                    "basin": p.get("pfaf_id"),
                    "value": p.get(columns[1]),  # raw ratio: compare values, never label strings
                    "label": p.get(columns[2]),
                },
                "geometry": shape(row["geometry"]).buffer(0),
            })
        ctx.emit("progress", f"Earth Engine · water {kind}: {len(rows)} basins{' (cache)' if cached else f' ({seconds:.1f} s)'}")
    usage["water"] = stats
    return features


def _heat(ctx: StageContext, source, outline, usage: dict):
    """Days above, and degree-days above, each threshold, per year: modelled today and 2050, every model."""
    grid = heat.box(outline.bounds)
    thresholds = list(source.heat_thresholds_c)
    bands = [f"{metric}_{heat.tag(t)}" for t in thresholds for metric in ("days", "dd")]
    jobs = []
    for model in source.heat_models:
        jobs.append(("now", model, "historical", tuple(source.heat_baseline_years)))
        jobs += [(scenario, model, scenario, tuple(source.heat_2050_years)) for scenario in source.heat_scenarios]
    stats = {"calls": 0, "from_cache": 0, "seconds": 0.0}

    def one(job):
        period, model, scenario, years = job
        key = {"q": "heat", "v": 1, "dataset": source.heat, "model": model, "scenario": scenario,
               "years": list(years), "thresholds": thresholds, "grid": grid}
        ask = lambda: heat.grid_request(heat.surface(source.heat, model, scenario, years, thresholds), grid).getInfo()["properties"]
        return job, earth_engine.cached_info(ctx.work_dir, key, ask)

    per_period: dict[str, dict] = {}
    with ThreadPoolExecutor(PARALLEL) as pool:
        for (period, model, scenario, years), (cells, seconds, cached) in pool.map(one, jobs):
            stats["calls"] += 1
            stats["from_cache"] += cached
            stats["seconds"] = round(stats["seconds"] + seconds, 1)
            per_period.setdefault(period, {})[model] = cells
            ctx.emit("progress", f"Earth Engine · heat: {model}, {scenario} {years[0]}-{years[1]}"
                     f"{' (cache)' if cached else f' ({seconds:.0f} s)'}", dataset="heat", model=model, scenario=scenario)
    ctx.emit("progress", f"Earth Engine · heat: {len(source.heat_models)} models x {len(jobs) // len(source.heat_models)} periods, "
             f"{grid['rows'] * grid['cols']} cells of 0.25°, {stats['from_cache']} from cache, {stats['seconds']:.0f} s", level="headline")
    usage["heat"] = stats
    data = {
        "dataset": source.heat,
        "grid": grid,
        "models": list(source.heat_models),
        "thresholds_c": thresholds,
        "periods": {
            "now": {"scenario": "historical", "years": list(source.heat_baseline_years), "label": "modelled today"},
            **{s: {"scenario": s, "years": list(source.heat_2050_years), "label": f"2050, {s}"} for s in source.heat_scenarios},
        },
        "units": {"days": "days a year with a daily maximum above the threshold",
                  "dd": "degree-days a year above the threshold (°C x days)"},
        "stats": "median, min and max across the models",
        "bands": {period: heat.combine(models, bands) for period, models in per_period.items()},
    }
    path = ctx.draft_dir / HEAT_FILE
    path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return path


def _floods(source, batch: list[dict]) -> dict:
    """Mapped flood events per parcel, 2000-2018, permanent water excluded."""
    import ee

    collection = ee.ImageCollection(source.floods)
    events = collection.map(lambda i: i.select("flooded").And(i.select("jrc_perm_water").Not())).sum().rename("events")
    image = events.addBands(events.gt(0).rename("any"))
    reducer = ee.Reducer.max().combine(ee.Reducer.mean(), sharedInputs=True)
    rows = image.reduceRegions(_feature_collection(batch), reducer, scale=250).getInfo()["features"]
    return {
        r["properties"]["id"]: {
            "flood_events_max": int(r["properties"].get("events_max") or 0),
            "flooded_share": round(r["properties"].get("any_mean") or 0.0, 3),
        }
        for r in rows
    }


def _land_cover(source, batch: list[dict]) -> dict:
    """Mangroves within the rule's buffer (R3), and the share of the parcel under tree cover (a forest flag)."""
    import ee

    cover = ee.ImageCollection(source.land_cover).first()
    parcels = _feature_collection(batch)
    near = cover.eq(source.mangrove_class).rename("mangrove").reduceRegions(
        parcels.map(lambda f: f.buffer(source.mangrove_buffer_m)), ee.Reducer.max(), scale=10
    )
    trees = cover.eq(source.tree_class).rename("tree").reduceRegions(parcels, ee.Reducer.mean(), scale=10)
    result = ee.Dictionary({"near": near.toList(len(batch)), "trees": trees.toList(len(batch))}).getInfo()
    out = {}
    for r in result["near"]:
        out[r["properties"]["id"]] = {"mangrove_within_buffer": bool(r["properties"].get("max"))}
    for r in result["trees"]:
        out.setdefault(r["properties"]["id"], {})["tree_share"] = round(r["properties"].get("mean") or 0.0, 3)
    return out


def _wdpa(source, batch: list[dict], outline, international: list[str]) -> dict:
    """WDPA areas each parcel overlaps, other than the international designations (stage 4 has those).

    Public WDPA now holds India's recorded forest land (Reserve and Protected
    Forests) and areas such as the draft Western Ghats eco-sensitive area. They
    are kept as raw overlaps; whether one excludes a site or flags it is a rule,
    decided at run time.
    """
    import ee

    areas = (
        ee.FeatureCollection(source.wdpa)
        .filterBounds(earth_engine.geometry(outline.simplify(0.02)))
        .filter(ee.Filter.inList("DESIG_ENG", international).Not())
    )

    def overlaps(parcel):
        shape_ = parcel.geometry()
        hits = areas.filterBounds(shape_).map(lambda a: ee.Feature(None, {
            "name": a.get("NAME"),
            "designation": a.get("DESIG_ENG"),
            "status": a.get("STATUS"),
            "m2": a.geometry().intersection(shape_, ee.ErrorMargin(10)).area(ee.ErrorMargin(10)),
        }))
        return ee.Feature(None, {
            "id": parcel.get("id"),
            "m2": shape_.area(ee.ErrorMargin(10)),
            "hits": hits.toList(50).map(lambda h: ee.Feature(h).toDictionary()),
        })

    rows = _feature_collection(batch).map(overlaps).getInfo()["features"]
    out = {}
    for r in rows:
        p = r["properties"]
        total = p["m2"] or 1.0
        hits = [h for h in p["hits"] if (h.get("m2") or 0) > 0]
        forest = [h for h in hits if h["designation"] in FOREST]
        other = [h for h in hits if h["designation"] not in FOREST]
        out[p["id"]] = {
            "forest_land_share": round(min(1.0, sum(h["m2"] for h in forest) / total), 3),
            "forest_land": _top(forest, total),
            "wdpa_other": _top(other, total),
        }
    return out


def _top(hits: list[dict], total: float, n: int = 5) -> list[dict]:
    hits = sorted(hits, key=lambda h: -h["m2"])[:n]
    return [{"name": h["name"], "designation": h["designation"], "share": round(h["m2"] / total, 3)} for h in hits]


# ---- 9b: joins in code --------------------------------------------------------


def joins_fingerprint(ctx: StageContext) -> dict:
    names = ["parcels.geojson", "protected_areas.geojson", "esz/osm_esz_unverified.geojson", "substations.csv", BASINS_FILE, HEAT_FILE, EE_FILE]
    return {"stage": "s09b-v3", "inputs": {n: geo.file_sha256(ctx.draft_dir / n) for n in names}}


def run_joins(ctx: StageContext) -> StageResult:
    from shapely.geometry import Point
    from shapely.strtree import STRtree

    outline = geo.region_outline(ctx.draft_dir)
    crs_m = geo.region_crs(outline)
    parcels = geo.read_collection(ctx.draft_dir / "parcels.geojson")
    protected = geo.read_collection(ctx.draft_dir / "protected_areas.geojson")
    zones = geo.read_collection(ctx.draft_dir / "esz" / "osm_esz_unverified.geojson")
    basins = geo.read_collection(ctx.draft_dir / BASINS_FILE)
    ee_answers = json.loads((ctx.draft_dir / EE_FILE).read_text(encoding="utf-8"))["parcels"]
    heat_grid = heat.HeatGrid.load(ctx.draft_dir / HEAT_FILE)
    with (ctx.draft_dir / "substations.csv").open(encoding="utf-8") as f:
        stations = list(csv.DictReader(f))

    protected_m = [geo.to_metres(p["geometry"], crs_m) for p in protected]
    zones_m = [geo.to_metres(z["geometry"], crs_m) for z in zones]
    stations_m = [geo.to_metres(Point(float(s["lon"]), float(s["lat"])), crs_m) for s in stations]
    trees = {
        "protected": STRtree(protected_m) if protected_m else None,
        "zones": STRtree(zones_m) if zones_m else None,
        "stations": STRtree(stations_m) if stations_m else None,
        "baseline": STRtree([b["geometry"] for b in basins if b["properties"]["kind"] == "baseline"]),
        "y2050": STRtree([b["geometry"] for b in basins if b["properties"]["kind"] == "y2050"]),
    }
    basin_rows = {k: [b for b in basins if b["properties"]["kind"] == k] for k in ("baseline", "y2050")}

    facts, missing_ee = {}, 0
    for parcel in parcels:
        props = parcel["properties"]
        shape_m = geo.to_metres(parcel["geometry"], crs_m)
        centre = parcel["geometry"].representative_point()
        measured = ee_answers.get(props["id"], {})
        missing_ee += not measured
        facts[props["id"]] = {
            "district": props.get("district"),
            "estate": props.get("estate"),
            "area_ha": props["area_ha"],
            "protected_areas": _overlaps_and_nearest(shape_m, protected, protected_m, trees["protected"]),
            "eco_sensitive_zones": _overlaps_and_nearest(shape_m, zones, zones_m, trees["zones"]),
            "grid": _grid(shape_m, stations, stations_m, trees["stations"]),
            "water": {k: _basin_value(centre, trees[k], basin_rows[k]) for k in ("baseline", "y2050")},
            "floods": {k: measured.get(k) for k in ("flood_events_max", "flooded_share")},
            "land_cover": {k: measured.get(k) for k in ("mangrove_within_buffer", "tree_share")},
            "forest_land": {"share": measured.get("forest_land_share"), "areas": measured.get("forest_land", [])},
            "wdpa_other": measured.get("wdpa_other", []),
            "heat": heat_grid.at(centre.x, centre.y) if heat_grid else None,
        }

    source = ctx.recipe().section("earth_engine")
    built = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    meta = {
        "built": built,
        "thresholds_applied": False,
        "metric_grid": crs_m,
        "provenance": {
            "protected_areas": "protected_areas.geojson (OpenStreetMap snapshot + WDPA international designations)",
            "eco_sensitive_zones": "esz/osm_esz_unverified.geojson (OpenStreetMap, not checked against the gazette)",
            "grid": "substations.csv (OpenStreetMap snapshot)",
            "water": f"{source.water_baseline} (bws_raw) and {source.water_future} ({source.water_2050_column}); basin of the parcel's centre",
            "floods": f"{source.floods}: most events at any 250 m pixel of the parcel, permanent water excluded",
            "land_cover": f"{source.land_cover}: class {source.mangrove_class} within {source.mangrove_buffer_m:g} m; class {source.tree_class} share",
            "forest_land": f"{source.wdpa}: Reserve and Protected Forest overlap",
            "heat": f"{source.heat}: {len(source.heat_models)} models, the 0.25° cell of the parcel's centre; "
                    f"days and degree-days a year above {', '.join(f'{t:g}' for t in source.heat_thresholds_c)} °C, "
                    f"modelled {source.heat_baseline_years[0]}-{source.heat_baseline_years[1]} and "
                    f"{source.heat_2050_years[0]}-{source.heat_2050_years[1]} ({', '.join(source.heat_scenarios)}); median across models",
        },
    }
    out = ctx.draft_dir / FACTS_FILE
    out.write_text(json.dumps({"meta": meta, "parcels": facts}, separators=(",", ":")), encoding="utf-8")
    if missing_ee:
        ctx.emit("warning", f"{missing_ee} parcels have no Earth Engine answers", level="headline")
    summary = _summary(facts)
    return StageResult(
        result=f"Facts for {len(facts):,} parcels: {summary['inside_protected_area']} touch a protected area, "
        f"{summary['flooded_at_least_once']} were flooded, {summary['water_worse_by_2050']} get worse water stress by 2050",
        outputs=[out],
        facts={"what_the_facts_show": summary, "file_mb": round(out.stat().st_size / 1e6, 1)},
    )


def _overlaps_and_nearest(shape_m, features, features_m, tree) -> dict:
    if tree is None:
        return {"inside": [], "nearest": None}
    inside = []
    for i in tree.query(shape_m, predicate="intersects"):
        share = features_m[i].intersection(shape_m).area / shape_m.area
        if share > 0:
            p = features[i]["properties"]
            inside.append({"name": p.get("name"), "category": p.get("category"), "source": p.get("source"), "share": round(share, 3)})
    index, distance = tree.query_nearest(shape_m, return_distance=True)
    p = features[int(index[0])]["properties"]
    return {
        "inside": sorted(inside, key=lambda x: -x["share"]),
        "nearest": {"name": p.get("name"), "category": p.get("category"), "km": round(float(distance[0]) / 1000, 2)},
    }


def _grid(shape_m, stations, stations_m, tree) -> dict:
    if tree is None:
        return {"nearest": None, "within_10km": 0}
    index, distance = tree.query_nearest(shape_m, return_distance=True)
    s = stations[int(index[0])]
    within = tree.query(shape_m.buffer(10_000), predicate="intersects")
    return {
        "nearest": {"id": s["id"], "name": s["name"], "kv": int(s["voltage_kv"]), "km": round(float(distance[0]) / 1000, 2)},
        "within_10km": len(within),
        "within_10km_400kv": sum(1 for i in within if int(stations[int(i)]["voltage_kv"]) >= 400),
    }


NO_DATA = -9999  # Aqueduct's code for "no value"


def _basin_value(point, tree, rows) -> dict | None:
    """The water stress of the basin under a point.

    Aqueduct also holds "No Data" polygons (value -9999) that overlap real basins
    in places, so those are skipped in favour of the real one underneath.
    """
    for i in sorted(int(h) for h in tree.query(point, predicate="intersects")):
        p = rows[i]["properties"]
        if p["value"] is not None and p["value"] != NO_DATA and p["value"] >= 0:
            return {"basin": p["basin"], "value": p["value"], "label": p["label"]}
    return None


def _summary(facts: dict) -> dict:
    values = list(facts.values())
    worse = sum(
        1 for f in values
        if f["water"]["baseline"] and f["water"]["y2050"]
        and f["water"]["baseline"]["value"] is not None and f["water"]["y2050"]["value"] is not None
        and f["water"]["y2050"]["value"] > f["water"]["baseline"]["value"]
    )
    return {
        "parcels": len(values),
        "inside_protected_area": sum(1 for f in values if f["protected_areas"]["inside"]),
        "inside_eco_sensitive_zone": sum(1 for f in values if f["eco_sensitive_zones"]["inside"]),
        "mangrove_within_buffer": sum(1 for f in values if f["land_cover"]["mangrove_within_buffer"]),
        "flooded_at_least_once": sum(1 for f in values if (f["floods"]["flood_events_max"] or 0) >= 1),
        "flooded_twice_or_more": sum(1 for f in values if (f["floods"]["flood_events_max"] or 0) >= 2),
        "on_forest_land": sum(1 for f in values if (f["forest_land"]["share"] or 0) > 0),
        "water_worse_by_2050": worse,
        "substation_within_10km": sum(1 for f in values if f["grid"]["within_10km"] > 0),
    }
