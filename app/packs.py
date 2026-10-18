"""Where region packs live, and a short description of each for the app.

Maharashtra's pack is a folder in git (regions/maharashtra). A region a judge
builds from the admin view is data in Cloud Storage (D35); the API keeps a
local copy of such a pack under SITING_PACK_CACHE and reads it exactly like a
folder in git, so nothing downstream knows the difference.
"""

import json
import os
from functools import lru_cache
from pathlib import Path

import yaml
from fastapi import HTTPException

NAME_OK = set("abcdefghijklmnopqrstuvwxyz_0123456789")


def _git_dir() -> Path:
    from app.regions import REGIONS_DIR

    return REGIONS_DIR


def cache_dir() -> Path:
    from app.store import REPO

    return Path(os.environ.get("SITING_PACK_CACHE") or REPO / ".packs")


def list_packs() -> list[str]:
    """Every region with a region.yaml: git first, then judge-built ones (synced from the bucket)."""
    from app.pack_store import sync_remote_packs

    sync_remote_packs()
    names = {p.parent.name for p in _git_dir().glob("*/region.yaml")}
    names |= {p.parent.name for p in cache_dir().glob("*/region.yaml")}
    return sorted(n for n in names if not n.startswith("_"))


def pack_dir(name: str) -> Path:
    """The folder holding a region's pack files. 404 when there is no such region."""
    if not name or not set(name) <= NAME_OK:
        raise HTTPException(404, f"Unknown region: {name}")
    if (_git_dir() / name / "region.yaml").exists():
        return _git_dir() / name
    from app.pack_store import sync_remote_pack

    # A judge-built pack changes while its build runs: refresh the local copy (throttled), then read it.
    if sync_remote_pack(name) or (cache_dir() / name / "region.yaml").exists():
        return cache_dir() / name
    raise HTTPException(404, f"Unknown region: {name}")


def is_judge_built(config: dict) -> bool:
    return config.get("origin") == "admin_view"


def status_label(config: dict) -> str:
    """What every screen says about a pack's standing (D43, D44)."""
    if config.get("status") == "published":
        return f"Published, version {config.get('version')}"
    if is_judge_built(config):
        approved = config.get("approved_by")
        return f"Draft: approved by {approved}, not reviewed by the team" if approved else "Draft: not reviewed"
    return "Draft: not published yet"


def pack_summary(name: str, detail: bool = False) -> dict:
    folder = pack_dir(name)
    config = yaml.safe_load((folder / "region.yaml").read_text(encoding="utf-8")) or {}
    meta = _facts_meta(str(folder / "parcel_facts.json"), _mtime(folder / "parcel_facts.json"))
    index = _layers_index(str(folder / "layers" / "index.json"), _mtime(folder / "layers" / "index.json"))
    summary = {
        "name": name,
        "label": config.get("label", name),
        "country": config.get("country"),
        "country_name": config.get("country_name") or config.get("country"),
        "status": config.get("status", "draft"),
        "published_on": config.get("published_on"),
        "status_label": status_label(config),
        "version": config.get("version", 0),
        "origin": config.get("origin", "git"),
        "bbox": config.get("bbox"),
        "camera": config.get("camera"),
        "built": meta.get("built"),
        "parcels": meta.get("parcels"),
        "layers": [l["id"] for l in index.get("layers", [])],
        "siting_ready": (folder / "parcel_facts.json").exists() and (folder / "rules.yaml").exists(),
    }
    if detail:
        summary["data"] = meta.get("provenance", {})
        summary["layer_resolution"] = index.get("resolution")
        summary["languages"] = config.get("languages")
    return summary


def _mtime(path: Path) -> float:
    return path.stat().st_mtime if path.exists() else 0.0


@lru_cache(maxsize=16)
def _facts_meta(path: str, mtime: float) -> dict:
    if not mtime:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {**data.get("meta", {}), "parcels": len(data.get("parcels", {}))}


@lru_cache(maxsize=16)
def _layers_index(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8")) if mtime else {}
