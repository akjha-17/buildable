"""The map's API on the real Maharashtra pack: packs, layers, the live count. Reads files only, no cloud calls."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def http(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SITING_ALLOW_DRAFT_PACKS", "1")
    monkeypatch.delenv("SITING_PACK_BUCKET", raising=False)
    return TestClient(app)


def test_packs_are_listed_with_their_standing(http):
    packs = {p["name"]: p for p in http.get("/api/regions").json()}
    mh = packs["maharashtra"]
    assert mh["parcels"] > 1000 and mh["siting_ready"] is True
    assert set(mh["layers"]) == {"water", "heat", "floods", "ruled_out", "grid"}
    assert mh["status_label"].startswith(("Published", "Draft"))


def test_every_layer_in_the_catalogue_can_be_read(http):
    index = http.get("/api/regions/maharashtra/layers").json()
    assert index["resolution"] == 6 and index["cells"] > 8000
    for layer in index["layers"]:
        body = http.get(f"/api/regions/maharashtra/layers/{layer['id']}").json()
        assert body["columns"][0] == "h3" and len(body["rows"]) > 1000, layer["id"]
    heat = next(l for l in index["layers"] if l["id"] == "heat")
    assert heat["compared"] is False and heat["default_threshold_c"] == 32  # D45, D46
    hot = http.get("/api/regions/maharashtra/layers/heat", params={"threshold": 29.4}).json()
    assert hot["columns"][:3] == ["h3", "days_now", "days_ssp245"]
    assert len(http.get("/api/regions/maharashtra/layers/grid").json()["points"]) > 100


def test_the_live_count_and_the_opening_view(http):
    near_mumbai = http.get("/api/regions/maharashtra/preview",
                           params={"lat": 19.03, "lon": 73.03, "max_distance_km": 80, "min_area_ha": 40}).json()
    assert near_mumbai["candidates"] > 50 and near_mumbai["pin_inside_pack"] is True
    assert 0 < near_mumbai["share_outside_pack"] < 1  # the circle reaches the sea
    japac = http.get("/api/layers/japac").json()
    assert japac["resolution"] == 3 and len(japac["rows"]) > 2000


def test_unknown_regions_and_layers_are_404(http):
    assert http.get("/api/regions/atlantis").status_code == 404
    assert http.get("/api/regions/maharashtra/layers/secret..file").status_code == 404
