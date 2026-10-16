"""Place names to coordinates, by code (CLAUDE.md §2: the model never produces coordinates).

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


def geocode(place: str, region: str = "in") -> list[dict]:
    """Candidate places for a name: [{name, lat, lon, kind}], best first. Empty when nothing matches."""
    import httpx

    from onboarding.adapters.osm_extract import use_os_certificates

    use_os_certificates()
    response = httpx.get(
        "https://maps.googleapis.com/maps/api/geocode/json",
        params={"address": place, "region": region, "key": _key()},
        timeout=20,
    ).json()
    if response.get("status") not in ("OK", "ZERO_RESULTS"):
        raise RuntimeError(f"Geocoding failed: {response.get('status')} {response.get('error_message', '')}")
    return [
        {
            "name": r["formatted_address"],
            "lat": round(r["geometry"]["location"]["lat"], 6),
            "lon": round(r["geometry"]["location"]["lng"], 6),
            "kind": (r.get("types") or ["place"])[0],
        }
        for r in response.get("results", [])
    ]
