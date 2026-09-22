"""Known-answer tests for screening. See known_answers.yaml.

Local (uses your Earth Engine login):
    pytest tests/test_known_answers.py -v
Against a deployed API (run after every deploy):
    $env:KAT_API_URL="https://siting-api-448879139123.asia-south1.run.app"; pytest tests -v
"""

import os
import warnings
from pathlib import Path

import pytest
import yaml

CASES = yaml.safe_load((Path(__file__).parent / "known_answers.yaml").read_text(encoding="utf-8"))
API_URL = os.environ.get("KAT_API_URL")


def screen(lat: float, lon: float) -> dict:
    params = {"lat": lat, "lon": lon, "region": CASES["region"]}
    if API_URL:
        import httpx

        try:  # trust the OS certificate store (needed behind TLS-inspecting networks)
            import truststore

            truststore.inject_into_ssl()
        except ImportError:
            pass

        r = httpx.get(f"{API_URL}/screen/point", params=params, timeout=120)
    else:
        from fastapi.testclient import TestClient

        from app.main import app

        r = TestClient(app).get("/screen/point", params=params)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("case", CASES["points"], ids=lambda c: c["id"])
def test_known_answer(case: dict) -> None:
    result = screen(case["lat"], case["lon"])
    pa, water, expect = result["protected_area"], result["water"], case["expect"]
    inside_names = [a["name"] for a in pa["inside_areas"]]

    if "inside" in expect:
        assert expect["inside"] in inside_names, f"expected inside {expect['inside']}, got {inside_names}"
    if expect.get("outside"):
        assert not pa["inside"], f"expected outside, but inside {inside_names}"
    if "nearest" in expect:
        assert pa["name"] == expect["nearest"], f"nearest was {pa['name']}"
        assert pa["nearest_km"] <= expect["max_km"], f"nearest is {pa['nearest_km']} km away"
    if expect.get("water_2050_gt_baseline"):
        assert water["projected_2050"] > water["baseline_stress"], water

    if not case.get("map_checked"):
        warnings.warn(f"{case['id']}: passed, but its expected answer isn't checked on a map yet")
