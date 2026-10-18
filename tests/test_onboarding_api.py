"""The Build screen's API: reading a build is open on a laptop; acting needs a signed-in user (D34)."""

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
    assert all(s["built"] for s in plan)  # every stage of the plan has code, both agents included (17 Oct)
    assert http.get("/api/onboarding/runs").json() == []
    config = http.get("/api/onboarding/config").json()
    assert config["local_admin"] is False and config["regions"] == ["demo"]
    assert config["can_act"] is False  # nobody is signed in
    assert config["limits"]["region_builds_per_user"] == 2  # D42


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


def test_actions_need_a_signed_in_user(client):
    """Hackathon (D34): any signed-in user may act; nobody signed in may not."""
    http, _ = client
    assert http.post("/api/onboarding/runs", json={"region": "demo"}).status_code == 401
    body = {"by": "Asha", "sha256": "x"}
    assert http.post("/api/onboarding/regions/demo/approvals/recipe", json=body).status_code == 401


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


def test_stopping_a_build(client, monkeypatch: pytest.MonkeyPatch):
    http, store = client
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    run = seed(store)  # working right now: the job's heartbeat ends it
    assert http.post(f"/api/onboarding/runs/{run.id}/stop").json()["status"] == "stopping"
    assert store.get_run(run.id).stop_requested is True

    # A build waiting for a person has no process to end: it is stopped at once.
    store.update_run(run.id, status="awaiting_recipe_approval")
    store.put_stage(run.id, StageRecord(key="s02", number="2", name="Boundary", kind="code", what="", status="waiting"))
    assert http.post(f"/api/onboarding/runs/{run.id}/stop").json()["status"] == "stopped"
    after = http.get(f"/api/onboarding/runs/{run.id}").json()
    assert after["run"]["status"] == "stopped" and after["stages"][1]["status"] == "stopped"
    assert after["events"][-1]["summary"].startswith("Build stopped by")
    assert http.post(f"/api/onboarding/runs/{run.id}/stop").status_code == 409  # already ended
    assert http.post("/api/onboarding/runs/nope-0000/stop").status_code == 404


def test_editing_a_pack_file(client, monkeypatch: pytest.MonkeyPatch):
    http, _ = client
    url = "/api/onboarding/regions/demo/files/recipe.yaml"
    assert http.get(url).json()["editable"] is False  # nobody is signed in
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    shown = http.get(url).json()
    assert shown["editable"] and "relation: 1" in shown["text"]

    edited = shown["text"].replace("name: Demo", "name: Demo region")
    saved = http.put(url, json={"text": edited, "sha256": shown["sha256"]})
    assert saved.status_code == 200 and saved.json()["sha256"] != shown["sha256"]
    # Saving over a version the person did not see is refused, and so is a file the build could not read.
    assert http.put(url, json={"text": edited, "sha256": shown["sha256"]}).status_code == 409
    assert http.put(url, json={"text": "osm: [unclosed", "sha256": saved.json()["sha256"]}).status_code == 422
    assert http.put(url, json={"text": "- a list", "sha256": saved.json()["sha256"]}).status_code == 422
    assert http.get("/api/onboarding/regions/demo/files/region.yaml").status_code == 404  # not an editable file


def test_reading_a_file_a_build_wrote(client, tmp_path: Path):
    from app.models import OutputFile

    http, store = client
    run = seed(store)
    regions = tmp_path / "regions"
    (regions / "demo" / "notes.md").write_text("# What the collector found", encoding="utf-8")
    store.put_stage(run.id, StageRecord(key="s02", number="2", name="Boundary", kind="code", what="", status="done",
                                        outputs=[OutputFile(path="notes.md", sha256="0" * 64, bytes=25)]))
    url = f"/api/onboarding/runs/{run.id}/outputs"
    shown = http.get(url, params={"path": "notes.md"}).json()
    assert shown["found"] and shown["text"].startswith("# What")
    assert http.get(url, params={"path": "recipe.yaml"}).status_code == 404  # not written by this build
    assert http.get(url, params={"path": "../secrets.txt"}).status_code == 404


def test_continuing_queues_the_build_at_once_so_a_second_press_is_refused(client, monkeypatch: pytest.MonkeyPatch):
    http, store = client
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    monkeypatch.setattr(api, "_launch_local", lambda region, run_id, args, store: None)  # the job itself is not started here
    run = seed(store)
    store.update_run(run.id, status="awaiting_recipe_approval", waiting_for="sign the recipe")
    first = http.post("/api/onboarding/runs", json={"region": "demo", "resume": run.id})
    assert first.status_code == 202 and store.get_run(run.id).status == "queued"
    again = http.post("/api/onboarding/runs", json={"region": "demo", "resume": run.id})
    assert again.status_code == 409


def test_pack_files_wait_while_a_build_runs(client, monkeypatch: pytest.MonkeyPatch):
    http, store = client
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    seed(store)  # running now: it would write these files back from its own copy
    shown = http.get("/api/onboarding/regions/demo/files/recipe.yaml").json()
    assert shown["editable"] is False and "running" in shown["why_not"]
    saved = http.put("/api/onboarding/regions/demo/files/recipe.yaml", json={"text": "osm: {}", "sha256": shown["sha256"]})
    assert saved.status_code == 403

