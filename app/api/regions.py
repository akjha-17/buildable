"""Region packs for the map: what exists, their outlines, their hexagon layers, and a live candidate count.

Everything here is read-only and public: a pack holds open data (OpenStreetMap,
WRI Aqueduct, CMIP6, WorldCover) and nothing about any user. Layer files are
served as written by stage 10, with a cache header, so the map can switch layers
and periods without asking again.
"""

import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Response

from app.packs import list_packs, pack_dir, pack_summary
from app.store import REPO

router = APIRouter(tags=["regions"])

CACHE = "public, max-age=600"
GLOBAL_DIR = REPO / "global"


def _json_file(path: Path) -> Response:
    if not path.exists():
        raise HTTPException(404, f"Not built yet: {path.name}")
    return Response(content=path.read_bytes(), media_type="application/json", headers={"Cache-Control": CACHE})


@router.get("/regions")
def regions() -> list[dict]:
    """Every region pack: published ones, and drafts labelled as drafts (a judge-built pack is a draft, D44)."""
    return [pack_summary(name) for name in list_packs()]


@router.get("/regions/{region}")
def region(region: str) -> dict:
    return pack_summary(region, detail=True)


@router.get("/regions/{region}/boundary")
def boundary(region: str) -> Response:
    """The region's outline, simplified to about 100 m: enough for the map, a fraction of the file."""
    return Response(content=_simplified(str(pack_dir(region) / "boundary.geojson"), 0.001), media_type="application/json",
                    headers={"Cache-Control": CACHE})


@router.get("/regions/{region}/outlines")
def outlines(region: str) -> Response:
    """Protected areas and eco-sensitive zones, simplified, for the Workspace map's outlines."""
    folder = pack_dir(region)
    features = []
    for path, kind in ((folder / "protected_areas.geojson", "protected_area"), (folder / "esz" / "osm_esz_unverified.geojson", "eco_sensitive_zone")):
        if path.exists():
            for f in json.loads(_simplified(str(path), 0.0005))["features"]:
                f["properties"] = {"kind": kind, **{k: f["properties"].get(k) for k in ("name", "category", "source", "source_url", "osm_url")}}
                features.append(f)
    body = json.dumps({"type": "FeatureCollection", "features": features,
                       "note": "Zone shapes from OpenStreetMap, not checked against the gazette."}, separators=(",", ":"))
    return Response(content=body, media_type="application/json", headers={"Cache-Control": CACHE})


@router.get("/regions/{region}/layers")
def layers(region: str) -> Response:
    """The layer catalogue stage 10 wrote: ids, labels, columns, units, sources and caveats."""
    return _json_file(pack_dir(region) / "layers" / "index.json")


@router.get("/regions/{region}/layers/{layer}")
def layer(region: str, layer: str, threshold: float | None = Query(None, description="heat only: one of the computed thresholds")) -> Response:
    """One layer's cells: {"columns": [...], "rows": [[h3, value, ...], ...]} (and points, for the grid)."""
    folder = pack_dir(region) / "layers"
    if layer == "heat":
        index = json.loads((folder / "index.json").read_text(encoding="utf-8")) if (folder / "index.json").exists() else {}
        spec = next((l for l in index.get("layers", []) if l["id"] == "heat"), None)
        if spec is None:
            raise HTTPException(404, "This pack has no heat layer")
        thresholds = spec["thresholds_c"]
        chosen = min(thresholds, key=lambda t: abs(t - (threshold if threshold is not None else spec.get("default_threshold_c", 32))))
        return _json_file(folder / f"{spec['files'][f'{chosen:g}']}.json")
    if not layer.replace("_", "").isalnum():
        raise HTTPException(404, f"Unknown layer: {layer}")
    return _json_file(folder / f"{layer}.json")


@router.get("/regions/{region}/sources")
def sources(region: str) -> list[dict]:
    """The pack's approved documents, for citations: title, issuer, status, link, and who found and approved each (D24)."""
    import yaml

    path = pack_dir(region) / "sources.yaml"
    entries = (yaml.safe_load(path.read_text(encoding="utf-8")) or []) if path.exists() else []
    keep = ("id", "title", "issuer", "date", "corpus", "status", "district", "language", "url",
            "found_by", "found_query", "found_on", "approved_by", "approved_on")
    return [{k: (str(e[k]) if k in ("date", "found_on", "approved_on") and e.get(k) else e.get(k)) for k in keep}
            for e in entries if e.get("approved")]


@router.get("/regions/{region}/build")
def build_report(region: str) -> Response:
    """How this region was built (D24): written by stage 12."""
    return _json_file(pack_dir(region) / "build_report.json")


@router.get("/regions/{region}/preview")
def preview(
    region: str,
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    max_distance_km: float = Query(gt=0, le=500),
    min_area_ha: float = Query(0, ge=0),
) -> dict:
    """How many candidate parcels a circle holds, for the Brief map's live count. Code only, under 50 ms."""
    from shapely.geometry import Point

    from app.api.runs import get_pack
    from onboarding import geo

    pack = get_pack(region)
    centre = geo.to_metres(Point(lon, lat), pack.crs_m)
    circle = centre.buffer(max_distance_km * 1000)
    hits = [pack.parcels[int(i)] for i in (pack.index.query(circle, predicate="intersects") if pack.index else [])]
    big = [p for p in hits if p["properties"]["area_ha"] >= min_area_ha and p["id"] in pack.facts]
    outline_m = geo.to_metres(pack.outline, pack.crs_m)
    inside_share = circle.intersection(outline_m).area / circle.area
    return {
        "region": pack.name,
        "candidates": len(big),
        "parcels_in_circle": len(hits),
        "area_ha": round(sum(p["properties"]["area_ha"] for p in big), 1),
        "pin_inside_pack": pack.outline.contains(Point(lon, lat)),
        "share_outside_pack": round(1 - inside_share, 3),
        "status": pack.config.get("status"),
    }


@router.get("/layers/japac")
def japac() -> Response:
    """The opening view: water stress today and in 2050 across JAPAC, as large hexagons."""
    return _json_file(GLOBAL_DIR / "japac_water.json")


@lru_cache(maxsize=32)
def _simplified(path: str, tolerance: float) -> str:
    from shapely.geometry import mapping, shape

    from onboarding.geo import rounded

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for f in data["features"]:
        f["geometry"] = rounded(mapping(shape(f["geometry"]).simplify(tolerance, preserve_topology=True)), 5)
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
