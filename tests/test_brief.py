"""The brief conversation, with the model and the geocoder replaced: what the model may fill, and what code does."""

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import box

from app.api import brief as brief_api
from app.api import runs as runs_api
from app.main import app
from app.runs.brief import BriefReading
from app.runs.store import MemorySitingStore
from tests.test_funnel import make_pack


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    store = MemorySitingStore()
    replies = []
    app.dependency_overrides[runs_api.get_store] = lambda: store
    pack = make_pack()
    pack.outline = box(72.0, 18.0, 75.0, 21.0)  # the region the hand-made parcels sit in
    monkeypatch.setattr(runs_api, "load_pack", lambda region: pack)
    monkeypatch.setattr(brief_api, "geocode", lambda place: [{"name": place, "lat": 19.0, "lon": 73.0, "kind": "locality"}] if place != "Atlantis" else [])
    monkeypatch.setattr(brief_api, "_model", lambda: (lambda prompt: replies.pop(0)))
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    yield TestClient(app), replies
    app.dependency_overrides.clear()


def test_first_turn_creates_a_draft_and_asks_for_what_is_missing(client):
    http, replies = client
    replies.append(BriefReading(place="Navi Mumbai", capacity_mw=200, clarify=["Within how many km of Navi Mumbai?"], reply="200 MW near Navi Mumbai."))
    first = http.post("/api/brief/turn", json={"message": "200 MW near Navi Mumbai"}).json()
    assert first["brief"]["anchor"] == {"name": "Navi Mumbai", "lat": 19.0, "lon": 73.0}  # coordinates from the geocoder
    assert first["field_sources"]["capacity_mw"] == "user" and first["field_sources"]["review_budget"] == "default"
    assert first["missing"] == ["max_distance_km", "online_year", "min_area_ha", "cooling"]
    assert not first["ready"]

    replies.append(BriefReading(max_distance_km=80, online_year=2029, min_area_ha=40, cooling="hybrid", reply="Got it."))
    second = http.post("/api/brief/turn", json={"run_id": first["run_id"], "message": "80 km, 2029, 40 ha, hybrid"}).json()
    assert second["field_sources"]["max_distance_km"] == "answered"
    assert second["missing"] == [] and second["region"] == "test" and second["ready"]


def test_a_place_the_geocoder_cannot_find_becomes_a_question(client):
    http, replies = client
    replies.append(BriefReading(place="Atlantis", reply="Atlantis."))
    turn = http.post("/api/brief/turn", json={"message": "somewhere in Atlantis"}).json()
    assert turn["brief"]["anchor"] is None
    assert any("couldn't find 'Atlantis'" in q for q in turn["clarify"])
