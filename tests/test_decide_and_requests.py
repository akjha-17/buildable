"""Your decision, "why this rank?", region requests, the daily limits and checkpoint B, without any model call."""

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app import docs_store
from app.api import runs as runs_api
from app.main import app
from app.runs.store import MemorySitingStore
from app.screening.rules import heat_at
from tests.test_funnel import make_pack
from tests.test_runs_api import BRIEF


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    store, docs = MemorySitingStore(), docs_store.MemoryDocStore()
    app.dependency_overrides[runs_api.get_store] = lambda: store
    app.dependency_overrides[docs_store.get_docs] = lambda: docs
    monkeypatch.setattr(runs_api, "load_pack", lambda region: make_pack())
    monkeypatch.setenv("SITING_LOCAL_ADMIN", "1")
    yield TestClient(app), store, docs
    app.dependency_overrides.clear()


def screened(http, store) -> tuple[str, list[dict]]:
    run_id = http.post("/api/runs", json={"brief": BRIEF}).json()["id"]
    http.post(f"/api/runs/{run_id}/start", params={"review": False})
    sites = [s for s in http.get(f"/api/runs/{run_id}/sites").json() if s["funnel_state"] == "shortlist"]
    return run_id, sorted(sites, key=lambda s: s["rank"])


def test_a_decision_that_differs_from_the_verdict_needs_a_reason(client):
    http, store, _ = client
    run_id, (first, second) = screened(http, store)
    store.update_site(run_id, first["id"], verdict="conditional")
    url = f"/api/runs/{run_id}/sites/{first['id']}/decision"
    assert http.post(url, json={"decision": "do_not_advance"}).status_code == 422
    ok = http.post(url, json={"decision": "do_not_advance", "reason": "Water supply is not documented"})
    assert ok.status_code == 200 and ok.json()["differs_from_ai"] is True
    site = http.get(f"/api/runs/{run_id}/sites/{first['id']}").json()
    assert site["decision"]["decision"] == "do_not_advance" and site["verdict"] == "conditional"  # both kept (D14)
    run = http.get(f"/api/runs/{run_id}").json()
    assert next(s for s in run["run"]["stages"] if s["key"] == "decision")["result"] == "1 of 2 decided"
    assert run["events"][-1]["kind"] == "decision"
    # The same as the verdict needs no reason; then every site is decided.
    store.update_site(run_id, second["id"], verdict="advance")
    assert http.post(f"/api/runs/{run_id}/sites/{second['id']}/decision", json={"decision": "advance"}).status_code == 200
    assert http.get(f"/api/runs/{run_id}").json()["run"]["status"] == "decided"


def test_why_this_rank_is_computed_by_code(client, monkeypatch: pytest.MonkeyPatch):
    from app.runs import decide

    monkeypatch.setattr(decide, "explain", lambda why: "explained")
    http, store, _ = client
    run_id, (first, second) = screened(http, store)
    why = http.post(f"/api/runs/{run_id}/whynot", json={"a": second["id"], "b": first["id"]}).json()
    assert why["kind"] == "ranked" and why["higher"] == first["id"] and why["lower"] == second["id"]
    assert why["deciding_measure"] == "water_2050" and why["swap_at"]["measure"] == "water_2050"
    assert why["explanation"] == "explained"
    dropped = next(s for s in http.get(f"/api/runs/{run_id}/sites").json() if s["funnel_state"] == "dropped")
    out = http.post(f"/api/runs/{run_id}/whynot", json={"a": first["id"], "b": dropped["id"]}).json()
    assert out["kind"] == "dropped" and out["dominated_by"]


def test_why_this_rank_leads_with_the_ai_verdicts(client, monkeypatch: pytest.MonkeyPatch):
    from app.runs import decide

    seen = {}
    monkeypatch.setattr(decide, "explain", lambda why: seen.setdefault("why", why) and "explained")
    http, store, _ = client
    run_id, (first, second) = screened(http, store)
    store.update_site(run_id, first["id"], verdict="conditional", confidence="medium",
                      verdict_reasons=["We find no documented water supply [w1]."])
    store.update_site(run_id, second["id"], verdict="advance", confidence="high",
                      verdict_reasons=["Recycled water is documented for the estate [w2]."], review={"critic_approved": True})
    why = http.post(f"/api/runs/{run_id}/whynot", json={"a": first["id"], "b": second["id"]}).json()
    ai = why["ai"]
    # Code ranked the first site higher, but the AI review gave the second the better verdict.
    assert ai["agreement"] == "contradicts" and ai["better_verdict"] == second["id"]
    assert ai["sites"][first["id"]]["reasons"] == ["The adjudicator finds no documented water supply."]
    assert ai["sites"][second["id"]]["critic_approved"] is True
    assert seen["why"]["ai"] == ai  # the model is given the verdicts, not only code's ranking
    plain = decide._plain_ai(why)
    assert plain.startswith(f"{first['id']}: conditional") and f"favours {second['id']}" in plain


def test_region_requests_are_listed_for_the_admin_view(client, monkeypatch: pytest.MonkeyPatch):
    import app.geocode as geocode

    monkeypatch.setattr(geocode, "geocode", lambda place, region=None: [
        {"label": "Johor, Malaysia", "lat": 1.9, "lon": 103.4, "country": "MY", "admin_area": "Johor"}])
    http, _, _ = client
    made = http.post("/api/region-requests", json={"place": "Johor, Malaysia", "note": "for a 300 MW campus"})
    assert made.status_code == 201 and made.json()["status"] == "open" and made.json()["lat"] == 1.9
    listed = http.get("/api/region-requests").json()
    assert [r["place"] for r in listed] == ["Johor, Malaysia"]


def test_daily_limits(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("SITING_LOCAL_ADMIN", raising=False)
    docs = docs_store.MemoryDocStore()
    for _ in range(5):
        docs_store.consume(docs, "judge-1", "siting_runs")
    with pytest.raises(docs_store.LimitReached):
        docs_store.consume(docs, "judge-1", "siting_runs")  # 5 a day each (D42)
    docs_store.consume(docs, "judge-2", "siting_runs")  # another person has their own five
    for uid in ("a", "a", "b", "b", "c", "c"):
        docs_store.consume(docs, uid, "region_builds")
    with pytest.raises(docs_store.LimitReached, match="everyone together"):
        docs_store.consume(docs, "d", "region_builds")  # 6 a day across everyone
    assert docs_store.used_today(docs, "a")["region_builds"] == {"used": 2, "limit": 2}


def test_anonymous_visitors_run_briefs_but_only_google_accounts_build(monkeypatch: pytest.MonkeyPatch):
    """D47: the user flow needs no sign-in; region builds need a Google account."""
    from app import auth

    monkeypatch.delenv("SITING_LOCAL_ADMIN", raising=False)
    anonymous = auth.User(uid="anon-1", anonymous=True)
    monkeypatch.setattr(auth, "current_user", lambda authorization=None: anonymous)
    with pytest.raises(Exception) as refused:
        auth.google_user("Bearer x")
    assert getattr(refused.value, "status_code", None) == 403
    google = auth.User(uid="g-1", name="A Judge")
    monkeypatch.setattr(auth, "current_user", lambda authorization=None: google)
    assert auth.google_user("Bearer x").uid == "g-1"


def test_siting_runs_have_a_cap_across_everyone(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("SITING_LOCAL_ADMIN", raising=False)
    monkeypatch.setenv("LIMIT_SITING_RUNS_PER_DAY", "3")
    docs = docs_store.MemoryDocStore()
    for uid in ("a", "b", "c"):
        docs_store.consume(docs, uid, "siting_runs")
    with pytest.raises(docs_store.LimitReached, match="everyone together"):
        docs_store.consume(docs, "d", "siting_runs")  # a renewed anonymous id doesn't get past it


def test_checkpoint_b_approves_the_chosen_documents(tmp_path: Path):
    from onboarding.approvals import approval_for, approve_pack

    (tmp_path / "REVIEW.md").write_text("# Review\n", encoding="utf-8")
    (tmp_path / "sources.yaml").write_text("# Documents.\n\n- id: old\n  title: Kept\n  approved: true\n", encoding="utf-8")
    drafts = [{"id": "a", "title": "A", "url": "https://a", "support": {}, "cell": "c01"},
              {"id": "b", "title": "B", "url": "https://b", "support": {}, "cell": "c02"}]
    approval = approve_pack(tmp_path, drafts, ["a"], "A Judge")
    entries = {e["id"]: e for e in yaml.safe_load((tmp_path / "sources.yaml").read_text(encoding="utf-8"))}
    assert entries["old"]["approved"] and entries["a"]["approved"] and entries["a"]["approved_by"] == "A Judge"
    assert entries["b"]["approved"] is False and entries["b"]["rejected_by"] == "A Judge"
    assert "support" not in entries["a"] and "cell" not in entries["a"]
    assert approval_for(tmp_path, "pack").by == "A Judge"
    (tmp_path / "REVIEW.md").write_text("# Review, changed\n", encoding="utf-8")
    assert approval_for(tmp_path, "pack") is None  # an edit voids the sign-off (D33)


def test_heat_is_read_at_the_nearest_computed_threshold():
    band = lambda m: {"median": m, "min": m - 10, "max": m + 10}
    facts = {"heat": {"now": {"days_29p4": band(300), "days_32": band(180), "dd_29p4": band(1100), "dd_32": band(400)},
                      "ssp245": {"days_29p4": band(330), "days_32": band(210), "dd_29p4": band(1300), "dd_32": band(500)}}}
    at = heat_at(facts, 31.0, "ssp245")
    assert at["threshold_c"] == 32 and at["days_now"] == 180 and at["days_2050"] == 210 and at["days_2050_range"] == [200, 220]
    assert heat_at({}, 32, "ssp245") == {}


def test_an_admin_rejects_a_region_request(client, monkeypatch: pytest.MonkeyPatch):
    import app.geocode as geocode

    monkeypatch.setattr(geocode, "geocode", lambda place, region=None: [])
    http, _, _ = client
    made = http.post("/api/region-requests", json={"place": "Somewhere, Nowhere"}).json()
    out = http.post(f"/api/region-requests/{made['id']}/reject", json={"reason": "No data for it yet"})
    assert out.status_code == 200 and out.json()["status"] == "rejected" and out.json()["rejected_reason"] == "No data for it yet"
    assert http.get("/api/region-requests").json()[0]["status"] == "rejected"
    assert http.post("/api/region-requests/nope/reject", json={}).status_code == 404
