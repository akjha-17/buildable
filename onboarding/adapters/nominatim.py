"""OpenStreetMap's geocoder (Nominatim) at build time: place names to map objects, by code.

Used to find a state's boundary relation from its name (a new region, D35) and to
place the named projects the collector reads about (precedents). Nominatim's
usage policy allows one request a second with an identifying user agent; answers
are cached on disk so a rebuild asks nothing.
"""

import hashlib
import json
import threading
import time
from pathlib import Path

BASE = "https://nominatim.openstreetmap.org"
AGENT = "SitingUnderConstraint/0.1 (hackathon prototype; region builds; one request a second)"
_lock = threading.Lock()
_last = 0.0


def _get(path: str, params: dict, cache_dir: Path | None, fmt: str = "jsonv2") -> object:
    """One Nominatim request. `search` answers jsonv2; `details` accepts only json."""
    import httpx

    from onboarding.adapters.osm_extract import use_os_certificates

    key = hashlib.sha256(json.dumps([path, params, fmt], sort_keys=True).encode()).hexdigest()
    cached = cache_dir / "nominatim" / f"{key}.json" if cache_dir else None
    if cached and cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    use_os_certificates()
    global _last
    with _lock:  # one request a second, across threads
        wait = 1.1 - (time.monotonic() - _last)
        if wait > 0:
            time.sleep(wait)
        response = httpx.get(f"{BASE}/{path}", params={**params, "format": fmt}, headers={"User-Agent": AGENT}, timeout=30)
        _last = time.monotonic()
    response.raise_for_status()
    data = response.json()
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(data), encoding="utf-8")
    return data


def search(query: str, country_code: str | None = None, limit: int = 5, cache_dir: Path | None = None, **extra) -> list[dict]:
    params = {"q": query, "limit": limit, "addressdetails": 1, "namedetails": 1, "extratags": 1, **extra}
    if country_code:
        params["countrycodes"] = country_code.lower()
    return list(_get("search", params, cache_dir) or [])


def state_relation(state: str, country: str, country_code: str | None, cache_dir: Path | None = None) -> dict | None:
    """The OpenStreetMap relation of a state or province: {relation, name, admin_level, bbox, lat, lon}."""
    for query in (f"{state}, {country}", state):
        for hit in search(query, country_code, limit=8, cache_dir=cache_dir):
            if hit.get("osm_type") != "relation" or hit.get("category") != "boundary" or hit.get("type") != "administrative":
                continue
            if hit.get("addresstype") not in ("state", "province", "region", "state_district", "territory"):
                continue
            details = _get("details", {"osmtype": "R", "osmid": hit["osm_id"]}, cache_dir, fmt="json") or {}
            south, north, west, east = (float(v) for v in hit["boundingbox"])
            names = hit.get("namedetails") or {}
            return {
                "relation": int(hit["osm_id"]),
                "name": names.get("name") or hit.get("name"),
                "name_en": names.get("name:en"),
                "admin_level": int(details.get("admin_level") or (hit.get("extratags") or {}).get("admin_level") or 4),
                "bbox": {"south": south, "west": west, "north": north, "east": east},
                "lat": float(hit["lat"]), "lon": float(hit["lon"]),
                "display_name": hit.get("display_name"),
            }
    return None


def place(name: str, country_code: str | None, cache_dir: Path | None = None) -> dict | None:
    """A place a page names, with how precisely it is known (city, locality, ...)."""
    hits = search(name, country_code, limit=1, cache_dir=cache_dir)
    if not hits:
        return None
    hit = hits[0]
    return {"lat": float(hit["lat"]), "lon": float(hit["lon"]), "precision": hit.get("addresstype") or hit.get("type"),
            "display_name": hit.get("display_name")}
