"""Load a region pack from regions/<name>/. The engine never hard-codes a region."""

from functools import lru_cache
from pathlib import Path

import yaml

REGIONS_DIR = Path(__file__).resolve().parents[1] / "regions"
DEFAULT_REGION = "maharashtra"


@lru_cache
def load_region(name: str = DEFAULT_REGION) -> dict:
    pack = REGIONS_DIR / name
    cfg = yaml.safe_load((pack / "region.yaml").read_text(encoding="utf-8"))
    cfg["dir"] = pack
    return cfg
