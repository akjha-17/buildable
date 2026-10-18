"""The siting run API on the hand-made pack, with runs kept in memory."""

import pytest
from fastapi.testclient import TestClient

from app.api import runs as runs_api
from app.main import app
from app.runs.store import MemorySitingStore
from tests.test_funnel import make_pack

BRIEF = {
    "anchor": {"name": "Here", "lat": 19.0, "lon": 73.0},
    "max_distance_km": 50,
    "capacity_mw": 100,
    "online_year": 2029,
    "min_area_ha": 40,
    "cooling": "hybrid",
}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    store = MemorySitingStore()
    app.dependency_overrides[runs_api.get_store] = lambda: store
    monkeypatch.setattr(runs_api, "load_pack", lambda region: make_pack())
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    yield TestClient(app), store
    app.dependency_overrides.clear()


def test_create_start_and_read_a_run(client):
    http, store = client
    created = http.post("/api/runs", json={"brief": BRIEF})
    assert created.status_code == 201
    run_id = created.json()["id"]
    assert created.json()["status"] == "draft" and created.json()["owner"] == "local"

    started = http.post(f"/api/runs/{run_id}/start", params={"review": False})
    assert started.status_code == 202
    run = started.json()
    assert run["status"] == "screened"
    assert run["funnel"]["candidates"] == 4 and run["funnel"]["shortlist"] == 2
    assert [s["status"] for s in run["stages"]][:4] == ["done", "done", "done", "done"]
    assert run["review_progress"]["queued"] == 2

    read = http.get(f"/api/runs/{run_id}").json()
    assert [e["stage"] for e in read["events"]] == ["brief", "candidates", "rules", "measurements"]
    assert http.get(f"/api/runs/{run_id}", params={"after": 3}).json()["events"][0]["stage"] == "measurements"

    sites = http.get(f"/api/runs/{run_id}/sites").json()
    assert {s["funnel_state"] for s in sites} == {"shortlist", "dropped", "excluded"}
    shortlisted = [s for s in sites if s["funnel_state"] == "shortlist"]
    assert all(s["review"]["status"] == "queued" for s in shortlisted)
    one = http.get(f"/api/runs/{run_id}/sites/{shortlisted[0]['id']}").json()
    assert one["provenance"]["run_id"] == run_id

    assert http.post(f"/api/runs/{run_id}/start").status_code == 409  # a run screens once


def test_incomplete_brief_cannot_start(client):
    http, _ = client
    run_id = http.post("/api/runs", json={"brief": {**BRIEF, "cooling": None}}).json()["id"]
    refused = http.post(f"/api/runs/{run_id}/start")
    assert refused.status_code == 422 and "cooling" in refused.json()["detail"]


def test_drafts_are_private_and_runs_need_sign_in(client, monkeypatch: pytest.MonkeyPatch):
    http, store = client
    run_id = http.post("/api/runs", json={"brief": BRIEF}).json()["id"]
    store.runs[run_id]["owner"] = "someone-else"
    assert http.get(f"/api/runs/{run_id}").status_code == 404  # someone else's brief in progress: as if it did not exist

    monkeypatch.delenv("SITING_LOCAL_ADMIN")
    assert http.get("/api/runs").status_code == 200  # siting needs no sign-in: the runs list is open to every visitor


def test_every_started_run_is_listed_and_others_open_read_only(client):
    """Hackathon (team's request, 18 Oct): the runs list shows everyone's started runs; only yours can be changed."""
    http, store = client
    theirs = http.post("/api/runs", json={"brief": BRIEF}).json()["id"]
    http.post(f"/api/runs/{theirs}/start", params={"review": False})
    store.runs[theirs]["owner"] = "someone-else"
    mine = http.post("/api/runs", json={"brief": BRIEF}).json()["id"]
    http.post(f"/api/runs/{mine}/start", params={"review": False})
    empty_draft = http.post("/api/runs", json={"brief": BRIEF}).json()["id"]  # never a word said: not listed
    their_draft = http.post("/api/runs", json={"brief": BRIEF}).json()["id"]
    store.runs[their_draft]["owner"] = "someone-else"
    store.runs[their_draft]["brief_messages"] = [{"role": "user", "text": "100 MW"}]

    listed = {r["id"]: r for r in http.get("/api/runs").json()}
    assert set(listed) == {theirs, mine}
    assert listed[mine]["yours"] and not listed[theirs]["yours"]
    assert "owner" not in listed[theirs] and "owner_name" not in listed[theirs]  # no names on the list
    assert empty_draft not in listed and their_draft not in listed

    read = http.get(f"/api/runs/{theirs}").json()["run"]
    assert read["read_only"] is True and http.get(f"/api/runs/{mine}").json()["run"]["read_only"] is False
    site = next(s for s in http.get(f"/api/runs/{theirs}/sites").json() if s["funnel_state"] == "shortlist")
    refused = http.post(f"/api/runs/{theirs}/sites/{site['id']}/decision", json={"decision": "advance"})
    assert refused.status_code == 403 and "read-only" in refused.json()["detail"]

    # Who decided is a name only its owner sees: everyone else reads "the run's owner", memo included.
    store.update_site(theirs, site["id"], decision={"decision": "advance", "by": "asha@example.org", "uid": "someone-else"},
                      memo={"markdown": "Advanced by asha@example.org on 18 Oct."})
    shown = http.get(f"/api/runs/{theirs}/sites/{site['id']}").json()
    assert shown["decision"]["by"] == "the run's owner" and shown["decision"]["uid"] is None
    assert "asha@" not in shown["memo"]["markdown"]
    assert http.get(f"/api/runs/{theirs}").json()["run"]["owner_name"] is None
