"""Place names to coordinates, by code (docs/project.md §2: the model never produces coordinates).

Google's Geocoding API, with a key that can call nothing else, read from Secret
Manager (or the GEOCODING_API_KEY environment variable, which is how Cloud Run
passes a secret to the service).
"""

import os
from functools import lru_cache

PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "aibuilder2026")


@lru_cache
def _key() -> str:
    if os.environ.get("GEOCODING_API_KEY"):
        return os.environ["GEOCODING_API_KEY"]
    from google.cloud import secretmanager

    name = f"projects/{PROJECT}/secrets/geocoding-key/versions/latest"
    return secretmanager.SecretManagerServiceClient().access_secret_version(name=name).payload.data.decode("utf-8")


def geocode(place: str, region: str | None = "in") -> list[dict]:
    """Candidate places for a name, best first; empty when nothing matches.

    Each: {name, label, lat, lon, kind, country (ISO alpha-2), country_name, admin_area,
    admin_area_code, bbox}. `region` biases the search to a country ("in"); None searches everywhere.
    """
    import httpx

    from onboarding.adapters.osm_extract import use_os_certificates

    use_os_certificates()
    params = {"address": place, "key": _key()}
    if region:
        params["region"] = region
    response = httpx.get("https://maps.googleapis.com/maps/api/geocode/json", params=params, timeout=20).json()
    if response.get("status") not in ("OK", "ZERO_RESULTS"):
        raise RuntimeError(f"Geocoding failed: {response.get('status')} {response.get('error_message', '')}")
    places = []
    for r in response.get("results", []):
        parts = {t: c for c in r.get("address_components", []) for t in c.get("types", [])}
        country, admin = parts.get("country", {}), parts.get("administrative_area_level_1", {})
        box = (r["geometry"].get("bounds") or r["geometry"].get("viewport") or {})
        places.append({
            "name": r["formatted_address"],
            "label": r["formatted_address"],
            "lat": round(r["geometry"]["location"]["lat"], 6),
            "lon": round(r["geometry"]["location"]["lng"], 6),
            "kind": (r.get("types") or ["place"])[0],
            "country": country.get("short_name"),
            "country_name": country.get("long_name"),
            "admin_area": admin.get("long_name"),
            "admin_area_code": admin.get("short_name"),
            "bbox": {"south": box["southwest"]["lat"], "west": box["southwest"]["lng"],
                     "north": box["northeast"]["lat"], "east": box["northeast"]["lng"]} if box else None,
        })
    return places
