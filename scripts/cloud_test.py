"""Exercise the deployed API's signed-in paths with a test user, without a browser.

    python scripts/cloud_test.py token          print who the test user is (checks the token works)
    python scripts/cloud_test.py siting         brief -> start -> background review on Cloud Run -> decision, memo, why, lens
    python scripts/cloud_test.py build "<state>" "<country>"   a judge's build: define -> job -> checkpoints A and B -> publish

A Firebase custom token (signed as the project's Firebase service account, via IAM)
is exchanged for an ordinary Firebase ID token: what a browser gets after Google
sign-in. Nothing in the sign-in settings changes.
"""

import json
import os
import sys
import time
from pathlib import Path

import httpx

PROJECT = "aibuilder2026"
API = "https://siting-api-448879139123.asia-south1.run.app/api"
# The web app's public Firebase key: FIREBASE_WEB_KEY, else VITE_FIREBASE_API_KEY from web/.env.local.
WEB_KEY = os.environ.get("FIREBASE_WEB_KEY") or next(
    (line.split("=", 1)[1].strip() for line in (Path(__file__).parents[1] / "web" / ".env.local").read_text(encoding="utf-8").splitlines()
     if line.startswith("VITE_FIREBASE_API_KEY=")), "") if (Path(__file__).parents[1] / "web" / ".env.local").exists() else os.environ.get("FIREBASE_WEB_KEY", "")
SIGNER = "firebase-adminsdk-fbsvc@aibuilder2026.iam.gserviceaccount.com"
UID = "cloud-test"


def id_token() -> str:
    import firebase_admin
    from firebase_admin import auth

    try:
        app = firebase_admin.get_app("cloud-test")
    except ValueError:
        app = firebase_admin.initialize_app(options={"projectId": PROJECT, "serviceAccountId": SIGNER}, name="cloud-test")
    custom = auth.create_custom_token(UID, {"name": "Cloud test"}, app=app).decode()
    answer = httpx.post(f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken?key={WEB_KEY}",
                        json={"token": custom, "returnSecureToken": True}, timeout=30)
    answer.raise_for_status()
    return answer.json()["idToken"]


class Client:
    def __init__(self):
        self.token, self.at = id_token(), time.monotonic()
        self.http = httpx.Client(timeout=120)

    def _headers(self):
        if time.monotonic() - self.at > 45 * 60:  # ID tokens last an hour
            self.token, self.at = id_token(), time.monotonic()
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, path, **params):
        r = self.http.get(API + path, params=params, headers=self._headers())
        return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text)

    def post(self, path, body=None, **params):
        r = self.http.post(API + path, json=body, params=params, headers=self._headers())
        return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text)


def show(label, result, keys=None):
    code, body = result
    if isinstance(body, dict) and keys:
        body = {k: body.get(k) for k in keys}
    text = json.dumps(body, ensure_ascii=False, default=str)
    print(f"{code} {label}: {text[:400]}", flush=True)
    return body


def siting(c: Client) -> None:
    show("usage before", c.get("/usage"))
    turn = show("brief turn 1", c.post("/brief/turn", {"message": "200 MW IT load within 80 km of Navi Mumbai, online 2029, 40 hectares, "
                                                                  "hybrid cooling, recycled water only, no potable water. Review only 2 sites."}),
                ["run_id", "missing", "ready", "assistant_message"])
    run_id = turn["run_id"]
    if turn.get("missing"):
        show("brief turn 2", c.post("/brief/turn", {"run_id": run_id, "message": "Yes, as stated."}), ["missing", "ready"])
    started = show("start", c.post(f"/runs/{run_id}/start", {"options": {"live_check": True}}), ["status", "funnel"])
    t = time.monotonic()
    while True:
        code, body = c.get(f"/runs/{run_id}")
        run = body["run"]
        print(f"   {time.monotonic() - t:5.0f}s {run['status']} {run['review_progress']} ${run.get('usage', {}).get('cost_usd', 0)}", flush=True)
        if run["status"] in ("awaiting_decision", "decided", "failed") or time.monotonic() - t > 900:
            break
        time.sleep(20)
    code, sites = c.get(f"/runs/{run_id}/sites")
    shortlist = sorted([s for s in sites if s["funnel_state"] == "shortlist"], key=lambda s: s["rank"])
    for s in shortlist:
        print(f"   {s['id']} rank {s['rank']} {s['verdict']} ({s['confidence']}) critic approved {s['review'].get('critic_approved')}")
    first = shortlist[0]
    if len(shortlist) > 1:
        show("why", c.post(f"/runs/{run_id}/whynot", {"a": shortlist[1]["id"], "b": first["id"]}), ["kind", "deciding_measure", "swap_at"])
    show("lens", c.get(f"/runs/{run_id}/sites/{first['id']}/lens/developer"), ["text"])
    decision = "conditional" if first["verdict"] != "conditional" else "conditional"
    reason = None if first["verdict"] == decision else "Cloud test: deciding conditional to exercise the reason rule"
    show("decision", c.post(f"/runs/{run_id}/sites/{first['id']}/decision", {"decision": decision, "reason": reason}), ["decision", "differs_from_ai"])
    memo = show("memo", c.post(f"/runs/{run_id}/sites/{first['id']}/memo"), ["model", "at"])
    code, body = c.post(f"/runs/{run_id}/sites/{first['id']}/memo")
    print("   memo opens:", (body.get("markdown") or "")[:300].replace("\n", " | "))
    show("usage after", c.get("/usage"))
    print("RUN", run_id)


def build(c: Client, state: str, country: str) -> None:
    show("config", c.get("/onboarding/config"), ["can_act", "where", "limits"])
    show("region request", c.post("/region-requests", {"place": f"{state}, {country}", "note": "cloud test"}), ["id", "label", "country", "status"])
    region = show("define", c.post("/onboarding/regions", {"state": state, "country": country}), ["region", "label", "relation", "extract"])
    name = region["region"]
    started = show("start build", c.post("/onboarding/runs", {"region": name}), ["run_id", "where", "execution"])
    run_id = started["run_id"]

    def wait_for(statuses, limit_s):
        t, seen = time.monotonic(), 0
        while time.monotonic() - t < limit_s:
            code, body = c.get(f"/onboarding/runs/{run_id}", after=seen)
            for e in body["events"]:
                seen = max(seen, e["seq"])
                if e["level"] == "headline":
                    print(f"   {e['ts'][11:19]} {e.get('stage') or 'run':<5} {e['summary'][:150]}", flush=True)
            if body["run"]["status"] in statuses:
                return body["run"]
            time.sleep(15)
        raise TimeoutError(f"still {body['run']['status']} after {limit_s} s")

    run = wait_for({"awaiting_recipe_approval", "failed"}, 1800)
    print("== stopped:", run["status"], run.get("waiting_for"))
    code, recipe = c.get(f"/onboarding/regions/{name}/recipe")
    print("   recipe has the scout's section:", "scout:" in (recipe.get("text") or ""))
    show("approve recipe", c.post(f"/onboarding/regions/{name}/approvals/recipe", {"by": "Cloud test (not a person's review)", "sha256": recipe["sha256"]}), ["by", "on"])
    show("resume", c.post("/onboarding/runs", {"region": name, "resume": run_id}), ["run_id", "execution"])
    run = wait_for({"awaiting_review", "failed", "done", "partial"}, 5400)
    print("== stopped:", run["status"])
    code, review = c.get(f"/onboarding/regions/{name}/review")
    drafts = review.get("drafts") or []
    keep = [d["id"] for d in drafts if not d.get("support_flags")]
    print(f"   REVIEW.md {len(review.get('text') or '')} chars; {len(drafts)} drafts, approving {len(keep)}")
    show("approve pack", c.post(f"/onboarding/regions/{name}/approvals/pack", {"by": "Cloud test (not a person's review)", "sha256": review["sha256"], "documents": keep}), ["by", "on"])
    show("resume", c.post("/onboarding/runs", {"region": name, "resume": run_id}), ["run_id", "execution"])
    run = wait_for({"done", "partial", "failed"}, 3600)
    print("== finished:", run["status"])
    show("region now", c.get(f"/regions/{name}"), ["status_label", "parcels", "layers", "siting_ready"])
    print("BUILD", name, run_id)


def resume(c: Client, name: str, run_id: str) -> None:
    """Continue a stopped build: resume it, sign checkpoint B through the API when it gets there, then publish."""
    def wait_for(statuses, limit_s, seen=0):
        t = time.monotonic()
        while time.monotonic() - t < limit_s:
            code, body = c.get(f"/onboarding/runs/{run_id}", after=seen)
            for e in body["events"]:
                seen = max(seen, e["seq"])
                if e["level"] == "headline" and not e["summary"].startswith(("Scout ·", "Collector c")):
                    print(f"   {e['ts'][11:19]} {e.get('stage') or 'run':<5} {e['summary'][:160]}", flush=True)
            if body["run"]["status"] in statuses and body["run"].get("updated_at", "") > started_at:
                return body["run"], seen
            time.sleep(15)
        raise TimeoutError(f"still {body['run']['status']} after {limit_s} s")

    code, body = c.get(f"/onboarding/runs/{run_id}")
    seen = max((e["seq"] for e in body["events"]), default=0)
    started_at = body["run"]["updated_at"]
    show("resume", c.post("/onboarding/runs", {"region": name, "resume": run_id}), ["run_id", "execution"])
    run, seen = wait_for({"awaiting_review", "failed", "done", "partial"}, 5400, seen)
    print("== stopped:", run["status"])
    if run["status"] != "awaiting_review":
        return
    code, review = c.get(f"/onboarding/regions/{name}/review")
    drafts = review.get("drafts") or []
    keep = [d["id"] for d in drafts if not d.get("support_flags")]
    print(f"   REVIEW.md {len(review.get('text') or '')} chars; {len(drafts)} drafts, approving {len(keep)}")
    show("approve pack", c.post(f"/onboarding/regions/{name}/approvals/pack", {"by": "Cloud test (not a person's review)",
                                                                               "sha256": review["sha256"], "documents": keep}), ["by", "on"])
    code, body = c.get(f"/onboarding/runs/{run_id}")
    started_at = body["run"]["updated_at"]
    show("resume", c.post("/onboarding/runs", {"region": name, "resume": run_id}), ["run_id", "execution"])
    run, seen = wait_for({"done", "partial", "failed"}, 3600, seen)
    print("== finished:", run["status"])
    show("region now", c.get(f"/regions/{name}"), ["status_label", "parcels", "layers", "siting_ready"])
    show("its layers", c.get(f"/regions/{name}/layers"), ["resolution", "cells"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        import truststore

        truststore.inject_into_ssl()
    except Exception:
        pass
    what = sys.argv[1]
    if what == "token":
        client = Client()
        show("onboarding config as the test user", client.get("/onboarding/config"), ["signed_in", "can_act", "where", "limits"])
    elif what == "siting":
        siting(Client())
    elif what == "build":
        build(Client(), sys.argv[2], sys.argv[3])
    elif what == "resume":
        resume(Client(), sys.argv[2], sys.argv[3])
