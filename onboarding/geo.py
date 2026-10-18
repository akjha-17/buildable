"""Geometry helpers shared by the build stages. Code does all geometry; no model ever does (docs/project.md §2)."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LICENCE = "© OpenStreetMap contributors, ODbL"


@lru_cache
def _transformers(crs_m: str):
    from pyproj import Transformer

    return (
        Transformer.from_crs("EPSG:4326", crs_m, always_xy=True),
        Transformer.from_crs(crs_m, "EPSG:4326", always_xy=True),
    )


def to_metres(geometry: Any, crs_m: str) -> Any:
    """Longitude/latitude to the region's metric grid (stage 2 chose it), for areas and distances."""
    import shapely

    forward, _ = _transformers(crs_m)
    return shapely.transform(geometry, lambda xy: _apply(forward, xy))


def to_degrees(geometry: Any, crs_m: str) -> Any:
    import shapely

    _, back = _transformers(crs_m)
    return shapely.transform(geometry, lambda xy: _apply(back, xy))


def _apply(transformer, xy):
    import numpy as np

    x, y = transformer.transform(xy[:, 0], xy[:, 1])
    return np.column_stack([x, y])


def rounded(value: Any, places: int = 6) -> Any:
    """6 decimals of a degree is about 0.1 m: finer than the data, and a third of the file size."""
    if isinstance(value, float):
        return round(value, places)
    if isinstance(value, (list, tuple)):
        return [rounded(v, places) for v in value]
    if isinstance(value, dict):
        return {k: rounded(v, places) for k, v in value.items()}
    return value


def write_collection(path: Path, features: list[dict], **meta: Any) -> Path:
    """A GeoJSON FeatureCollection; `meta` goes in as foreign members (data date, licence)."""
    from shapely.geometry import mapping

    path.parent.mkdir(parents=True, exist_ok=True)
    collection = {
        "type": "FeatureCollection",
        **meta,
        "features": [
            {"type": "Feature", "properties": f["properties"], "geometry": rounded(mapping(f["geometry"]))}
            for f in features
        ],
    }
    path.write_text(json.dumps(collection, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path


def read_collection(path: Path) -> list[dict]:
    """Features as {"properties", "geometry" (shapely)}."""
    from shapely.geometry import shape

    if not path.exists():
        raise FileNotFoundError(f"{path.name} is missing from the draft pack: run the stage that writes it first")
    data = json.loads(path.read_text(encoding="utf-8"))
    return [{"properties": f["properties"], "geometry": shape(f["geometry"])} for f in data["features"]]


def region_outline(draft_dir: Path) -> Any:
    """The region's outline from stage 2."""
    return read_collection(draft_dir / "boundary.geojson")[0]["geometry"]


def utm_epsg(lon: float, lat: float) -> str:
    """The UTM zone around a point: a metric grid for distances and buffers."""
    zone = int((lon + 180) // 6) + 1
    return f"EPSG:{(32600 if lat >= 0 else 32700) + zone}"


def region_crs(outline: Any) -> str:
    """The region's metric grid: the UTM zone at the outline's centre, as stage 2 records it."""
    centre = outline.centroid
    return utm_epsg(centre.x, centre.y)


def file_sha256(path: Path) -> str | None:
    """The hash of an input file, for a stage's fingerprint; None when the file is missing."""
    import hashlib

    if not path.exists():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def km_to_degrees(km: float) -> float:
    """A rough margin for selecting features near the outline, not a measurement."""
    return km / 111.0
