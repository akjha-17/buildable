"""Stage 3, Global coverage: do the global datasets answer everywhere inside the outline?

One Earth Engine request samples points spread over the region in every global
dataset the pack relies on (water stress today and 2050, floods, land cover,
heat) and records how many points each one answers at, with its version. A
dataset with gaps is reported, not hidden: a parcel in a gap gets "unknown",
never a guess.
"""

from onboarding import geo
from onboarding.adapters import earth_engine
from onboarding.stages.base import StageContext, StageResult

POINTS = 40


def fingerprint(ctx: StageContext) -> dict:
    return {"stage": "s03-v1", "boundary": geo.file_sha256(ctx.draft_dir / "boundary.geojson"),
            "earth_engine": ctx.recipe().section("earth_engine").model_dump()}


def sample_points(outline, n: int = POINTS) -> list[tuple[float, float]]:
    """Points on an even grid inside the outline: the same points every time."""
    import math

    from shapely.prepared import prep

    inside = prep(outline)
    minx, miny, maxx, maxy = outline.bounds
    found, side = [], int(math.sqrt(n)) + 2
    while len(found) < n and side < 200:
        found = []
        for i in range(side):
            for j in range(side):
                x = minx + (i + 0.5) * (maxx - minx) / side
                y = miny + (j + 0.5) * (maxy - miny) / side
                from shapely.geometry import Point

                if inside.contains(Point(x, y)):
                    found.append((round(x, 4), round(y, 4)))
        side += 2
    step = max(1, len(found) // n)
    return found[::step][:n]


def run(ctx: StageContext) -> StageResult:
    import ee

    source = ctx.recipe().section("earth_engine")
    outline = geo.region_outline(ctx.draft_dir)
    points = sample_points(outline)
    earth_engine.init()

    def ask():
        fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point(list(p)), {"i": i}) for i, p in enumerate(points)])
        baseline = ee.FeatureCollection(source.water_baseline).filter(ee.Filter.gte("bws_raw", 0))
        future = ee.FeatureCollection(source.water_future).filter(ee.Filter.gte(source.water_2050_column, 0))
        # Event-based: an image exists only where a flood was mapped, so "no image here" means no flood, not no data.
        floods = ee.ImageCollection(source.floods).select("flooded").max().unmask(0)
        cover = ee.ImageCollection(source.land_cover).first().unmask(-1)
        heat = (ee.ImageCollection(source.heat).filter(ee.Filter.eq("model", source.heat_models[0]))
                .filter(ee.Filter.eq("scenario", "historical")).filterDate("2000-06-01", "2000-06-02").select("tasmax").first().unmask(-1))

        def per_point(f):
            g = f.geometry()
            return f.set({
                "water_today": baseline.filterBounds(g).size().gt(0),
                "water_2050": future.filterBounds(g).size().gt(0),
                "floods": floods.reduceRegion(ee.Reducer.first(), g, 250).values().get(0),
                "land_cover": cover.reduceRegion(ee.Reducer.first(), g, 10).values().get(0),
                "heat": heat.reduceRegion(ee.Reducer.first(), g, 27_830).values().get(0),
            })

        return [f["properties"] for f in fc.map(per_point).getInfo()["features"]]

    key = {"q": "coverage", "v": 2, "points": points, "datasets": [source.water_baseline, source.water_future, source.floods, source.land_cover, source.heat]}
    rows, seconds, cached = earth_engine.cached_info(ctx.work_dir, key, ask)
    names = {"water_today": source.water_baseline, "water_2050": source.water_future, "floods": source.floods,
             "land_cover": source.land_cover, "heat": source.heat}
    coverage = {}
    for name, dataset in names.items():
        if name.startswith("water"):  # 1 when a basin with a value lies under the point
            answered = sum(1 for r in rows if r.get(name) in (1, True))
        else:  # images: -1 is "no data at this point"; 0 is a real value (no flood)
            answered = sum(1 for r in rows if r.get(name) is not None and r.get(name) != -1)
        coverage[name] = {"dataset": dataset, "answered": answered, "of": len(rows)}
    coverage["floods"]["note"] = "event-based: a point outside every mapped flood counts as no flood"
    gaps = [n for n, c in coverage.items() if c["answered"] < c["of"]]
    for n in gaps:
        ctx.emit("warning", f"{names[n]} answers at {coverage[n]['answered']} of {coverage[n]['of']} sample points", level="headline")
    line = ", ".join(f"{n.replace('_', ' ')} {c['answered']}/{c['of']}" for n, c in coverage.items())
    return StageResult(
        result=("Every global dataset covers the outline" if not gaps else f"{len(gaps)} datasets have gaps") + f" ({line})",
        facts={"points": len(rows), "coverage": coverage, "earth_engine": {"requests": 1, "from_cache": cached, "seconds": round(seconds, 1)}},
    )
