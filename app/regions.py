"""Load a region pack from regions/<name>/. The engine never hard-codes a region."""

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

REGIONS_DIR = Path(__file__).resolve().parents[1] / "regions"
DEFAULT_REGION = "maharashtra"


def _pack_folder(name: str) -> Path:
    """regions/<name> in git, or the local copy of a judge-built pack (app/packs.py)."""
    from fastapi import HTTPException

    from app.packs import pack_dir

    try:
        return pack_dir(name)
    except HTTPException:
        raise FileNotFoundError(f"No region pack '{name}'")


def _stamp(folder: Path) -> tuple:
    """Changes when the pack's files do, so a publish or a finished build is picked up without a restart."""
    names = ("region.yaml", "rules.yaml", "assumptions.yaml", "parcel_facts.json", "parcels.geojson")
    return tuple((folder / n).stat().st_mtime if (folder / n).exists() else 0 for n in names)


def load_region(name: str = DEFAULT_REGION) -> dict:
    folder = _pack_folder(name)
    return _load_region(name, str(folder), _stamp(folder))


@lru_cache(maxsize=32)
def _load_region(name: str, folder: str, stamp: tuple) -> dict:
    cfg = yaml.safe_load((Path(folder) / "region.yaml").read_text(encoding="utf-8"))
    cfg["dir"] = Path(folder)
    return cfg


class PackNotPublished(RuntimeError):
    pass


@dataclass
class Pack:
    """A region pack in memory: parcels with a spatial index, their facts, and the rules."""

    name: str
    config: dict
    rules: Any  # RulesFile
    parcels: list[dict]  # {"id", "properties", "geometry" (degrees), "geometry_m"}
    facts: dict[str, dict]
    facts_meta: dict
    crs_m: str
    outline: Any = None  # the region's boundary, degrees
    assumptions: dict = field(default_factory=dict)  # assumptions.yaml: water-use factors, heat settings
    index: Any = field(default=None)  # STRtree over geometry_m

    def __post_init__(self):
        from shapely.strtree import STRtree

        self.index = STRtree([p["geometry_m"] for p in self.parcels]) if self.parcels else None


def drafts_allowed() -> bool:
    """A draft pack may be used on a developer's machine, never on the deployed service."""
    return os.environ.get("SITING_ALLOW_DRAFT_PACKS") == "1"


def usable_for_siting(config: dict) -> bool:
    """Published packs, whoever built them; any draft on a developer's machine."""
    return config.get("status") == "published" or drafts_allowed()


def pack_for_point(lat: float, lon: float) -> str | None:
    """The published pack whose outline holds the point: the default region first, then the others by name."""
    from app.packs import list_packs

    names = sorted(list_packs(), key=lambda n: (n != DEFAULT_REGION, n))
    for name in names:
        try:
            config = load_region(name)
        except FileNotFoundError:
            continue
        box = config.get("bbox") or {}
        if not usable_for_siting(config) or not (box.get("south", 90) <= lat <= box.get("north", -90)
                                                 and box.get("west", 180) <= lon <= box.get("east", -180)):
            continue
        folder = _pack_folder(name)
        if not (folder / "parcel_facts.json").exists() or not (folder / "boundary.geojson").exists():
            continue
        from shapely.geometry import Point

        if _outline(str(folder / "boundary.geojson"), (folder / "boundary.geojson").stat().st_mtime).contains(Point(lon, lat)):
            return name
    return None


@lru_cache(maxsize=16)
def _outline(path: str, mtime: float):
    from shapely.geometry import shape

    return shape(json.loads(Path(path).read_text(encoding="utf-8"))["features"][0]["geometry"])


def load_pack(name: str = DEFAULT_REGION) -> Pack:
    """A pack in memory, read again only when its files change. Refuses a pack the siting app may not use."""
    folder = _pack_folder(name)
    config = load_region(name)
    if not usable_for_siting(config):
        raise PackNotPublished(f"The {name} pack is {config.get('status', 'draft')}, not published")
    if not (folder / "parcel_facts.json").exists() or not (folder / "rules.yaml").exists():
        raise PackNotPublished(f"The {name} pack has no parcel facts or rules yet: its build hasn't got that far")
    return _load_pack(name, str(folder), _stamp(folder))


@lru_cache(maxsize=8)
def _load_pack(name: str, folder: str, stamp: tuple) -> Pack:
    from shapely.geometry import shape

    from app.models import RulesFile
    from onboarding import geo

    config = load_region(name)
    pack_dir = Path(folder)
    rules = RulesFile.model_validate(yaml.safe_load((pack_dir / "rules.yaml").read_text(encoding="utf-8")))
    facts = json.loads((pack_dir / "parcel_facts.json").read_text(encoding="utf-8"))
    collection = json.loads((pack_dir / "parcels.geojson").read_text(encoding="utf-8"))
    outline = shape(json.loads((pack_dir / "boundary.geojson").read_text(encoding="utf-8"))["features"][0]["geometry"])
    crs_m = geo.region_crs(outline)
    parcels = []
    for feature in collection["features"]:
        geometry = shape(feature["geometry"])
        parcels.append({
            "id": feature["properties"]["id"],
            "properties": feature["properties"],
            "geometry": geometry,
            "geometry_m": geo.to_metres(geometry, crs_m),
        })
    assumptions_path = pack_dir / "assumptions.yaml"
    assumptions = yaml.safe_load(assumptions_path.read_text(encoding="utf-8")) if assumptions_path.exists() else {}
    return Pack(name, config, rules, parcels, facts["parcels"], facts.get("meta", {}), crs_m, outline, assumptions or {})
