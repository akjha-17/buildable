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


@lru_cache
def load_region(name: str = DEFAULT_REGION) -> dict:
    pack = REGIONS_DIR / name
    cfg = yaml.safe_load((pack / "region.yaml").read_text(encoding="utf-8"))
    cfg["dir"] = pack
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
    index: Any = field(default=None)  # STRtree over geometry_m

    def __post_init__(self):
        from shapely.strtree import STRtree

        self.index = STRtree([p["geometry_m"] for p in self.parcels]) if self.parcels else None


def drafts_allowed() -> bool:
    """A draft pack may be used on a developer's machine, never on the deployed service."""
    return os.environ.get("SITING_ALLOW_DRAFT_PACKS") == "1"


@lru_cache
def load_pack(name: str = DEFAULT_REGION) -> Pack:
    """Read a pack once per process. The siting app refuses a pack that isn't published (CLAUDE.md §7)."""
    from shapely.geometry import shape

    from app.models import RulesFile
    from onboarding import geo

    config = load_region(name)
    if config.get("status") != "published" and not drafts_allowed():
        raise PackNotPublished(f"The {name} pack is {config.get('status', 'draft')}, not published")
    pack_dir = config["dir"]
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
    return Pack(name, config, rules, parcels, facts["parcels"], facts.get("meta", {}), crs_m, outline)
