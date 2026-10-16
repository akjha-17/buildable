"""Earth Engine lookups for one point. Deterministic: no model calls in this package."""

import json
import os
from functools import lru_cache

import ee

from app.regions import load_region

PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "aibuilder2026")
NEARBY_RADIUS_M = 50_000

# WDPA statuses that count as real protection. "Proposed" never excludes.
# World Heritage sites use "Inscribed", so filtering on "Designated" alone drops them.
REAL_STATUSES = ["Designated", "Inscribed", "Established"]

_initialised = False


def _init() -> None:
    global _initialised
    if not _initialised:
        ee.Initialize(project=PROJECT)
        _initialised = True


def _first_properties(collection: ee.FeatureCollection, point: ee.Geometry) -> dict | None:
    """Properties of the polygon containing the point, or None (e.g. open sea)."""
    feature = collection.filterBounds(point).first().getInfo()
    return feature["properties"] if feature else None


@lru_cache
def _national_layer(region: str) -> ee.FeatureCollection:
    """National parks and sanctuaries for the region (built from OpenStreetMap).

    Public WDPA has none of India's national protected areas, so this layer is
    required. Read from the Earth Engine asset when it exists; otherwise send the
    committed GeoJSON with the request. Same Earth Engine code path either way.
    """
    cfg = load_region(region)["protected_areas"]
    try:
        ee.data.getAsset(cfg["ee_asset"])
        return ee.FeatureCollection(cfg["ee_asset"])
    except ee.EEException:
        path = load_region(region)["dir"] / cfg["file"]
        return ee.FeatureCollection(json.loads(path.read_text(encoding="utf-8")))


@lru_cache
def _international_designations(region: str) -> tuple[str, ...]:
    """The WDPA designations the region's recipe counts as protected areas (rule R1).

    Public WDPA now also holds India's recorded forest land (Reserve and
    Protected Forests, about 46,000 polygons in Maharashtra alone). That is not a
    protected area under rule R1, so only the recipe's designations are used.
    """
    import yaml

    recipe = yaml.safe_load((load_region(region)["dir"] / "recipe.yaml").read_text(encoding="utf-8")) or {}
    return tuple((recipe.get("protected_areas") or {}).get("wdpa_designations") or [])


def _international_layer(area: ee.Geometry, region: str) -> ee.FeatureCollection:
    """Ramsar, World Heritage and Biosphere polygons from WDPA, in the national layer's shape.

    filterBounds comes first: mapping over all 200k+ WDPA areas worldwide before
    narrowing to the search area made one lookup take minutes.
    """
    return (
        ee.FeatureCollection("WCMC/WDPA/current/polygons")
        .filterBounds(area)
        .filter(ee.Filter.inList("DESIG_ENG", list(_international_designations(region))))
        .filter(ee.Filter.inList("STATUS", REAL_STATUSES))
        .map(
            lambda f: ee.Feature(
                f.geometry(),
                {"name": f.get("NAME"), "category": f.get("DESIG_ENG"), "source": "WDPA (public)"},
            )
        )
    )


def _protected_area(point: ee.Geometry, region: str) -> dict:
    search_area = point.buffer(NEARBY_RADIUS_M)
    nearby = _national_layer(region).filterBounds(search_area).merge(_international_layer(search_area, region))
    # WDPA also records some areas only as points: no boundary, so they can flag
    # "protected area nearby" but can never decide "inside".
    points = ee.FeatureCollection("WCMC/WDPA/current/points").filterBounds(search_area)
    fields = ["name", "category", "source"]
    result = ee.Dictionary(
        {
            # Exact containment test, not "distance == 0" (distance has an error margin).
            "inside": nearby.filter(ee.Filter.intersects(".geo", point, maxError=1))
            .toList(20)
            .map(lambda f: ee.Feature(f).toDictionary(fields)),
            "nearest": nearby.map(lambda f: f.set("dist_m", f.geometry().distance(point, 10)))
            .sort("dist_m")
            .toList(1)
            .map(lambda f: ee.Feature(f).toDictionary(fields + ["dist_m"])),
            "points": points.map(
                lambda f: ee.Feature(
                    None,
                    {"name": f.get("NAME"), "category": f.get("DESIG_ENG"),
                     "dist_m": f.geometry().distance(point, 10)},
                )
            )
            .toList(20)
            .map(lambda f: ee.Feature(f).toDictionary()),
        }
    ).getInfo()  # one round trip for all three questions

    nearest = result["nearest"][0] if result["nearest"] else None
    return {
        "inside": bool(result["inside"]),
        "inside_areas": result["inside"],
        "nearest_km": round(nearest["dist_m"] / 1000, 2) if nearest else None,
        "name": nearest and nearest["name"],
        "category": nearest and nearest["category"],
        "source": nearest and nearest["source"],
        "points_nearby": [
            {"name": p["name"], "category": p["category"], "km": round(p["dist_m"] / 1000, 2)}
            for p in result["points"]
        ],
        "caveat": "Boundaries from OpenStreetMap and WDPA; screening only. "
        "Verify any hit with the forest department.",
    }


def _water(point: ee.Geometry) -> dict:
    baseline = _first_properties(
        ee.FeatureCollection("WRI/Aqueduct_Water_Risk/V4/baseline_annual"), point
    )
    future = _first_properties(
        ee.FeatureCollection("WRI/Aqueduct_Water_Risk/V4/future_annual"), point
    )
    return {
        "baseline_stress": baseline and baseline["bws_raw"],
        "baseline_label": baseline and baseline["bws_label"],
        "projected_2050": future and future["bau50_ws_x_r"],
        "projected_2050_label": future and future["bau50_ws_x_l"],
        "basin": baseline and baseline.get("pfaf_id"),
        "scale_caveat": "basin-level; screening only",
    }


@lru_cache(maxsize=256)
def _check_rounded(lat: float, lon: float, region: str) -> dict:
    _init()
    point = ee.Geometry.Point([lon, lat])  # Earth Engine takes [lon, lat]
    return {
        "lat": lat,
        "lon": lon,
        "region": region,
        "protected_area": _protected_area(point, region),
        "water": _water(point),
    }


def point_check(lat: float, lon: float, region: str) -> dict:
    # Round to ~100 m so repeated clicks on the same spot hit the cache, not Earth Engine.
    return _check_rounded(round(lat, 3), round(lon, 3), region)
