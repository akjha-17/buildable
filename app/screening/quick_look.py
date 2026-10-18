"""The quick look (D27): global facts for a pin outside every region pack, live from Earth Engine.

No region pack is involved, so no parcels, rules or documents: only what global
datasets say about that point. Answers are cached per H3 cell (resolution 7,
about 5 km²), so asking about the same spot again costs nothing.
"""

import json

from onboarding.adapters import earth_engine

BASELINE = ("WRI/Aqueduct_Water_Risk/V4/baseline_annual", "bws_raw", "bws_label")
FUTURE = ("WRI/Aqueduct_Water_Risk/V4/future_annual", "bau50_ws_x_r", "bau50_ws_x_l")
FLOODS = "GLOBAL_FLOOD_DB/MODIS_EVENTS/V1"
LAND_COVER = "ESA/WorldCover/v200"
WDPA = "WCMC/WDPA/current/polygons"
COVER_NAMES = {10: "Tree cover", 20: "Shrubland", 30: "Grassland", 40: "Cropland", 50: "Built-up", 60: "Bare or sparse",
               70: "Snow and ice", 80: "Permanent water", 90: "Herbaceous wetland", 95: "Mangroves", 100: "Moss and lichen"}


def quick_look(lat: float, lon: float) -> dict:
    import ee

    earth_engine.init()
    point = ee.Geometry.Point([lon, lat])
    area = point.buffer(10_000)

    def first(dataset, columns):
        f = ee.FeatureCollection(dataset).filterBounds(point).filter(ee.Filter.gte(columns[0], 0)).first()
        return ee.Algorithms.If(f, ee.Feature(f).toDictionary(columns), None)

    events = ee.ImageCollection(FLOODS).map(lambda i: i.select("flooded").And(i.select("jrc_perm_water").Not())).sum()
    cover = ee.ImageCollection(LAND_COVER).first()
    nearby = ee.FeatureCollection(WDPA).filterBounds(area).map(
        lambda f: ee.Feature(None, {"name": f.get("NAME"), "designation": f.get("DESIG_ENG"), "status": f.get("STATUS"),
                                    "km": f.geometry().distance(point, 100).divide(1000)})
    ).sort("km").limit(5)
    answer = ee.Dictionary({
        "today": first(BASELINE[0], list(BASELINE[1:])),
        "y2050": first(FUTURE[0], list(FUTURE[1:])),
        "floods": events.reduceRegion(ee.Reducer.max(), point.buffer(1000), 250).get("flooded"),
        "cover": cover.reduceRegion(ee.Reducer.mode(), point.buffer(100), 10).get("Map"),
        "protected_nearby": nearby.toList(5).map(lambda f: ee.Feature(f).toDictionary()),
    }).getInfo()
    today, y2050 = answer.get("today") or {}, answer.get("y2050") or {}
    cover_class = answer.get("cover")
    return {
        "lat": lat, "lon": lon,
        "water": {
            "today": today.get(BASELINE[1]), "today_label": today.get(BASELINE[2]),
            "y2050": y2050.get(FUTURE[1]), "y2050_label": y2050.get(FUTURE[2]),
            "source": "WRI Aqueduct 4.0 (business as usual for 2050)", "caveat": "Basin scale: screening only.",
        },
        "floods": {"events_within_1km": int(answer.get("floods") or 0), "source": f"{FLOODS}, 2000-2018, permanent water excluded"},
        "land_cover": {"class": cover_class, "label": COVER_NAMES.get(cover_class), "source": f"{LAND_COVER} (2021)"},
        "protected_within_10km": [
            {"name": p.get("name"), "designation": p.get("designation"), "status": p.get("status"), "km": round(p.get("km") or 0, 1)}
            for p in answer.get("protected_nearby") or []
        ],
        "protected_caveat": "Public WDPA only: some countries' national parks are missing from it (India's are).",
        "not_available": "Parcels, hard rules, grid, documents and the AI review need a region pack. Request this region to get one.",
    }


def cached_quick_look(docs, lat: float, lon: float) -> tuple[dict, bool]:
    import h3

    cell = h3.latlng_to_cell(lat, lon, 7)
    hit = docs.get("quick_look_cache", cell)
    if hit:
        return json.loads(hit["answer"]), True
    lat_c, lon_c = h3.cell_to_latlng(cell)
    answer = quick_look(round(lat_c, 5), round(lon_c, 5))
    answer["cell"] = cell
    docs.set("quick_look_cache", cell, {"answer": json.dumps(answer)})
    return answer, False
