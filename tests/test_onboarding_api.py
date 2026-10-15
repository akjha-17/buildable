"""The Build screen's API: reading a build is open, driving one is local-only."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import onboarding as api
from app.main import app
from app.models import OnboardingRun, RunEvent, StageRecord
from app.store import LocalStore

RECIPE = "osm: {url: https://example.org/x-latest.osm.pbf}\nboundary: {from: osm, relation: 1, name: Demo}\n"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    regions = tmp_path / "regions"
    (regions / "demo").mkdir(parents=True)
    (regions / "demo" / "region.yaml").write_text("name: demo\n", encoding="utf-8")
    (regions / "demo" / "recipe.yaml").write_text(RECIPE, encoding="utf-8")
    store = LocalStore(tmp_path / "runs")
    app.dependency_overrides[api.get_store] = lambda: store
    app.dependency_overrides[api.get_regions_dir] = lambda: regions
    monkeypatch.delenv("SITING_LOCAL_ADMIN", raising=False)
    yield TestClient(app), store
    app.dependency_overrides.clear()


def seed(store: LocalStore) -> OnboardingRun:
    run = OnboardingRun(id="2026-10-11-ab12", region="demo", stage_keys=["s00", "s02"])
    store.create_run(run)
    # Written out of order on purpose: the API returns them in plan order.
    store.put_stage(run.id, StageRecord(key="s02", number="2", name="Boundary", kind="code", what=""))
    store.put_stage(run.id, StageRecord(key="s00", number="0", name="Define", kind="person", what="", status="done"))
    for n in range(3):
        store.append_event(run.id, RunEvent(stage="s00", kind="progress", summary=f"step {n}"))
    return run


def test_plan_is_served_before_any_build_exists(client):
    http, _ = client
    plan = http.get("/api/onboarding/stages").json()
    assert [s["number"] for s in plan][:4] == ["0", "1", "A", "2"]
    assert {s["number"]: s["built"] for s in plan}["1"] is False  # the scout is not built
    assert http.get("/api/onboarding/runs").json() == []
    assert http.get("/api/onboarding/config").json() == {"local_admin": False, "regions": ["demo"]}


def test_run_is_read_incrementally(client):
    http, store = client
    run = seed(store)

    first = http.get(f"/api/onboarding/runs/{run.id}").json()
    assert first["run"]["status"] == "running" and first["run"]["stale"] is False
    assert [s["key"] for s in first["stages"]] == ["s00", "s02"]
    assert [e["seq"] for e in first["events"]] == [1, 2, 3]

    later = http.get(f"/api/onboarding/runs/{run.id}", params={"after": 2}).json()
    assert [e["summary"] for e in later["events"]] == ["step 2"]

    assert http.get("/api/onboarding/runs/nope").status_code == 404
    assert http.get("/api/onboarding/runs/..%2F..%2Fsecrets").status_code == 404


def test_actions_are_refused_unless_local_admin(client):
    http, _ = client
    assert http.post("/api/onboarding/runs", json={"region": "demo"}).status_code == 403
    body = {"by": "Asha", "sha256": "x"}
    assert http.post("/api/onboarding/regions/demo/approvals/recipe", json=body).status_code == 403


def test_approving_the_recipe_that_was_shown(client, monkeypatch: pytest.MonkeyPatch):
    http, _ = client
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    url = "/api/onboarding/regions/demo/recipe"

    shown = http.get(url).json()
    assert shown["exists"] and shown["approval"] is None and "relation: 1" in shown["text"]

    # Approving a hash other than the file's current one is refused.
    stale = http.post("/api/onboarding/regions/demo/approvals/recipe", json={"by": "Asha", "sha256": "0" * 64})
    assert stale.status_code == 409

    ok = http.post("/api/onboarding/regions/demo/approvals/recipe", json={"by": "Asha", "sha256": shown["sha256"]})
    assert ok.status_code == 200 and ok.json()["by"] == "Asha"
    assert http.get(url).json()["approval"]["by"] == "Asha"

    assert http.get("/api/onboarding/regions/nowhere/recipe").status_code == 404


def test_a_second_build_of_the_same_region_is_refused(client, monkeypatch: pytest.MonkeyPatch):
    http, store = client
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    seed(store)  # a build that is running right now
    refused = http.post("/api/onboarding/runs", json={"region": "demo"})
    assert refused.status_code == 409 and "already running" in refused.json()["detail"]
    assert http.post("/api/onboarding/runs", json={"region": "nowhere"}).status_code == 404
