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
    # The place decides the region: the test pack holds anything inside its outline, a second pack holds Johor.
    from shapely.geometry import Point

    monkeypatch.setattr(brief_api, "pack_for_point", lambda lat, lon: "test" if pack.outline.contains(Point(lon, lat))
                        else ("johor" if 1.2 <= lat <= 2.8 and 102.3 <= lon <= 104.8 else None))
    monkeypatch.setattr(brief_api, "load_region", lambda name: {"version": 1})
    places = {"Johor Bahru": (1.49, 103.74), "Johor": (1.93, 103.36)}
    kinds = {"Johor": "administrative_area_level_1"}  # a whole state
    monkeypatch.setattr(brief_api, "geocode", lambda place: [] if place == "Atlantis" else [
        {"name": place, "lat": places.get(place, (19.0, 73.0))[0], "lon": places.get(place, (19.0, 73.0))[1],
         "kind": kinds.get(place, "locality")}])

    def model(prompt):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(brief_api, "_model", lambda: model)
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


def test_the_place_decides_the_region(client):
    """A place inside another published pack moves the run to that pack."""
    http, replies = client
    replies.append(BriefReading(place="Johor Bahru", capacity_mw=150, reply="150 MW near Johor Bahru."))
    turn = http.post("/api/brief/turn", json={"message": "150 MW near Johor Bahru"}).json()
    assert turn["region"] == "johor" and turn["brief"]["region"] == "johor"


def test_cooling_is_one_of_three_and_compare_water_only_when_asked(client):
    """Cooling has no "compare" (team's request, 18 Oct); comparing water sources needs the user's own words."""
    import pydantic

    with pytest.raises(pydantic.ValidationError):
        BriefReading(cooling="compare", reply="x")
    http, replies = client
    replies.append(BriefReading(place="Navi Mumbai", water_source="compare", reply="Comparing both."))
    first = http.post("/api/brief/turn", json={"message": "near Navi Mumbai"}).json()
    assert first["brief"]["water_source"] is None and "Comparing both" not in first["assistant_message"]


def test_a_whole_state_is_not_a_search_centre(client):
    http, replies = client
    replies.append(BriefReading(place="Johor", capacity_mw=50, reply="50 MW in Johor."))
    turn = http.post("/api/brief/turn", json={"message": "50 MW in Johor"}).json()
    assert turn["brief"]["anchor"] is None and turn["brief"]["capacity_mw"] == 50
    assert any("whole state or country" in q for q in turn["clarify"])


def test_values_out_of_range_are_asked_again_and_field_names_become_words(client):
    http, replies = client
    replies.append(BriefReading(online_year=1999, max_distance_km=5000, reply="Got it: closed_loop, max_distance_km set."))
    turn = http.post("/api/brief/turn", json={"message": "by 1999 within 5000 km"}).json()
    assert turn["brief"]["online_year"] is None and turn["brief"]["max_distance_km"] is None
    assert any("go live" in q for q in turn["clarify"]) and any("out of range" in q for q in turn["clarify"])

    replies.append(BriefReading(cooling="closed_loop", reply="Got it: closed_loop, within max_distance_km."))
    words = http.post("/api/brief/turn", json={"run_id": turn["run_id"], "message": "closed loop"}).json()
    assert words["assistant_message"] == "Got it: closed-loop, within search radius."


def test_a_slow_model_leaves_the_brief_unchanged(client):
    """A turn that fails saves nothing, so a person who sends it again isn't answered twice."""
    http, replies = client
    replies.append(BriefReading(place="Navi Mumbai", capacity_mw=200, reply="200 MW near Navi Mumbai."))
    first = http.post("/api/brief/turn", json={"message": "200 MW near Navi Mumbai"}).json()
    replies.append(TimeoutError("read timed out"))
    slow = http.post("/api/brief/turn", json={"run_id": first["run_id"], "message": "80 km"})
    assert slow.status_code == 503 and "unchanged" in slow.json()["detail"]
    run = http.get(f"/api/runs/{first['run_id']}").json()["run"]
    assert len(run["brief_messages"]) == 2 and run["brief"]["max_distance_km"] is None


def test_the_prompt_knows_today():
    from datetime import date

    from app.models import Brief
    from app.runs.brief import read_turn

    seen = []
    read_turn(Brief(), [], "online next year", call_model=lambda prompt: seen.append(prompt) or BriefReading(reply="ok"),
              today=date(2026, 10, 18))
    assert "Today is 2026-10-18" in seen[0] and '"next year" is 2027' in seen[0]


def test_a_slow_answer_is_overtaken_by_a_second_call():
    """Gemini's latency has a long tail: if no answer has come by the next start time, the same call runs again."""
    import threading
    import time

    from app.runs.brief import hedged

    calls = []
    lock = threading.Lock()

    def call():
        with lock:
            calls.append(len(calls))
            n = calls[-1]
        time.sleep(2.0 if n == 0 else 0.05)  # the first attempt hangs, the second answers at once
        return n

    started = time.monotonic()
    assert hedged(call, starts=(0, 0.2, 0.4), limit=3) == 1
    assert time.monotonic() - started < 1.0 and len(calls) == 2


def test_failed_attempts_start_the_next_and_the_last_error_is_raised():
    import pytest as _pytest

    from app.runs.brief import hedged

    attempts = []

    def failing():
        attempts.append(1)
        raise RuntimeError("504 DEADLINE_EXCEEDED")

    with _pytest.raises(RuntimeError, match="504"):
        hedged(failing, starts=(0, 5, 10), limit=20)  # no waiting: a failure starts the next attempt at once
    assert len(attempts) == 3

    import time

    with _pytest.raises(TimeoutError):
        hedged(lambda: time.sleep(1), starts=(0,), limit=0.2)
