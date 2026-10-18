"""Siting runs: create one from a brief, screen it, review it, decide, and read it back.

A run belongs to whoever created it; only they can read it, apart from the public
sample run, which anyone can read without signing in (D21). Starting a review
counts against the daily limit (D42).
"""

import os
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app.auth import User, current_user, optional_user
from app.docs_store import DocStore, LimitReached, consume, get_docs, used_today
from app.models import Brief, SitingRun
from app.regions import DEFAULT_REGION, PackNotPublished, load_pack
from app.runs import service
from app.runs.store import FirestoreSitingStore, MemorySitingStore, SitingStore
from app.screening.funnel import BriefIncomplete

router = APIRouter(tags=["runs"])


@lru_cache
def _store() -> SitingStore:
    # SITING_STORE=memory keeps runs in this process only: for trying the API with no cloud project.
    return MemorySitingStore() if os.environ.get("SITING_STORE") == "memory" else FirestoreSitingStore()


def get_store() -> SitingStore:
    return _store()


def get_pack(region: str):
    try:
        return load_pack(region)
    except PackNotPublished as error:
        raise HTTPException(409, str(error))
    except FileNotFoundError:
        raise HTTPException(404, f"No region pack '{region}'")


def readable(store: SitingStore, run_id: str, user: User | None) -> SitingRun:
    run = store.get_run(run_id)
    if run is None or not (run.is_sample or (user is not None and run.owner == user.uid)):
        raise HTTPException(404 if user else 401, f"Unknown run: {run_id}" if user else "Sign in with Google to see this run")
    return run


def owned(store: SitingStore, run_id: str, user: User) -> SitingRun:
    """A run its owner may change. The sample run is read-only for everyone."""
    run = readable(store, run_id, user)
    if run.owner != user.uid:
        raise HTTPException(403, "The sample run is read-only: start your own run to decide")
    return run


class NewRun(BaseModel):
    brief: Brief
    region: str = DEFAULT_REGION


@router.post("/runs", status_code=201)
def create(body: NewRun, user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> dict:
    pack = get_pack(body.region)
    anchor = body.brief.anchor
    if anchor and anchor.lat is not None and pack.outline is not None:
        from shapely.geometry import Point

        if not pack.outline.contains(Point(anchor.lon, anchor.lat)):
            raise HTTPException(422, f"That place is outside the {pack.config.get('label', pack.name)} region pack")
    run = service.create_run(store, body.brief.model_copy(update={"region": pack.name}), user.uid, user.name, pack)
    return run.model_dump(mode="json")


@router.get("/runs")
def list_runs(user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> list[dict]:
    return [
        {k: v for k, v in r.model_dump(mode="json").items() if k in ("id", "status", "region", "brief", "funnel", "created_at", "usage")}
        for r in store.list_runs(user.uid)
    ]


@router.get("/runs/sample")
def sample(docs: DocStore = Depends(get_docs), store: SitingStore = Depends(get_store)) -> dict:
    """The public sample run: anyone can open it without signing in (D21)."""
    pointer = docs.get("config", "sample_run")
    run = store.get_run(pointer["run_id"]) if pointer else None
    if run is None or not run.is_sample:
        raise HTTPException(404, "No sample run has been chosen yet")
    return {"run_id": run.id, "brief": run.brief.model_dump(mode="json"), "status": run.status}


@router.get("/usage")
def usage(user: User = Depends(current_user), docs: DocStore = Depends(get_docs)) -> dict:
    """What this person has used today against the limits (D42), for the screens to say before a button fails."""
    return used_today(docs, user.uid)


class StartOptions(BaseModel):
    live_check: bool = True  # D28: on by default


class StartBody(BaseModel):
    options: StartOptions = Field(default_factory=StartOptions)


@router.post("/runs/{run_id}/start", status_code=202)
def start(
    run_id: str,
    background: BackgroundTasks,
    body: StartBody | None = None,
    review: bool = Query(True, description="Run the AI review after screening"),
    user: User = Depends(current_user),
    store: SitingStore = Depends(get_store),
    docs: DocStore = Depends(get_docs),
) -> dict:
    """Screen now (under a second), answer 202, then review the shortlist in the background.

    The answer comes back before the review starts, so the browser never waits on
    the agents; the Pipeline screen follows them through the run's events.
    """
    run = owned(store, run_id, user)
    if run.status != "draft":
        raise HTTPException(409, f"This run has already started (it is {run.status})")
    missing = run.brief.missing()
    if missing:
        raise HTTPException(422, f"The brief still needs: {', '.join(missing)}")
    pack = get_pack(run.region)
    if review:
        try:
            consume(docs, user.uid, "siting_runs")
        except LimitReached as error:
            raise HTTPException(429, error.message)
    options = (body or StartBody()).options.model_dump()
    store.update_run(run_id, options=options)
    try:
        run = service.start_run(store, run_id, pack)
    except BriefIncomplete as error:
        raise HTTPException(422, str(error))
    if review and run.status == "screened":
        from app.runs.review import review_run

        background.add_task(review_run, store, run_id, pack)
    return run.model_dump(mode="json")


@router.post("/runs/{run_id}/sites/{site_id}/review", status_code=202)
def retry_review(run_id: str, site_id: str, background: BackgroundTasks, user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> dict:
    """Review one shortlisted site again, after a failure."""
    from app.runs.review import Usage, review_site

    run = owned(store, run_id, user)
    site = store.get_site(run_id, site_id)
    if site is None or site.funnel_state != "shortlist":
        raise HTTPException(404, f"No shortlisted site {site_id}")
    if (site.review or {}).get("status") == "running":
        raise HTTPException(409, "This site is being reviewed right now")
    background.add_task(review_site, store, run_id, site, get_pack(run.region), run.brief.model_dump(), run.options, Usage())
    return {"queued": site_id}


@router.get("/runs/{run_id}")
def get_run(run_id: str, after: int = Query(0, ge=0), user: User | None = Depends(optional_user), store: SitingStore = Depends(get_store)) -> dict:
    """The run and the events after `after`, for the Pipeline screen to ask once a second."""
    run = readable(store, run_id, user)
    return {"run": run.model_dump(mode="json"), "events": [e.model_dump(mode="json") for e in store.list_events(run_id, after)]}


@router.get("/runs/{run_id}/sites")
def list_sites(run_id: str, user: User | None = Depends(optional_user), store: SitingStore = Depends(get_store)) -> list[dict]:
    readable(store, run_id, user)
    return [s.model_dump(mode="json") for s in store.list_sites(run_id)]


@router.get("/runs/{run_id}/sites/{site_id}")
def get_site(run_id: str, site_id: str, user: User | None = Depends(optional_user), store: SitingStore = Depends(get_store)) -> dict:
    readable(store, run_id, user)
    site = store.get_site(run_id, site_id)
    if site is None:
        raise HTTPException(404, f"Unknown site: {site_id}")
    return site.model_dump(mode="json")


@router.get("/runs/{run_id}/parcels")
def parcels(run_id: str, user: User | None = Depends(optional_user), store: SitingStore = Depends(get_store)) -> Response:
    """The run's candidate parcels as shapes, for the Workspace map: id, fate, rank, verdict, decision."""
    import json

    from shapely.geometry import mapping

    from onboarding.geo import rounded

    run = readable(store, run_id, user)
    pack = get_pack(run.region)
    by_parcel = {p["id"]: p for p in pack.parcels}
    features = []
    for site in store.list_sites(run_id):
        parcel = by_parcel.get(site.parcel_id)
        if parcel is None:
            continue
        features.append({
            "type": "Feature",
            "geometry": rounded(mapping(parcel["geometry"].simplify(0.0001, preserve_topology=True)), 5),
            "properties": {"site_id": site.id, "name": site.name, "funnel_state": site.funnel_state, "rank": site.rank,
                           "verdict": site.verdict, "decision": (site.decision or {}).get("decision"),
                           "area_ha": site.area_ha, "source": site.source},
        })
    body = json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":"))
    return Response(content=body, media_type="application/json")


class DecisionBody(BaseModel):
    decision: Literal["advance", "conditional", "do_not_advance"]
    reason: str | None = Field(None, max_length=2000)


@router.post("/runs/{run_id}/sites/{site_id}/decision")
def decide(run_id: str, site_id: str, body: DecisionBody, user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> dict:
    """Your decision, separate from the AI verdict (D14). A reason is required when they differ."""
    from app.runs.decide import DecisionRefused, record_decision

    run = owned(store, run_id, user)
    site = store.get_site(run_id, site_id)
    if site is None:
        raise HTTPException(404, f"Unknown site: {site_id}")
    try:
        return record_decision(store, run, site, body.decision, body.reason, user.name or user.email or user.uid, user.uid)
    except DecisionRefused as error:
        raise HTTPException(422, str(error))


@router.post("/runs/{run_id}/sites/{site_id}/memo")
def memo(run_id: str, site_id: str, user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> dict:
    """The siting memo for an Advance or Conditional decision, written once and kept on the site."""
    from app.runs.decide import DecisionRefused, write_memo

    run = owned(store, run_id, user)
    site = store.get_site(run_id, site_id)
    if site is None:
        raise HTTPException(404, f"Unknown site: {site_id}")
    if site.memo and site.memo.get("decision_at") == (site.decision or {}).get("at"):
        return site.memo
    try:
        written = write_memo(run, site, get_pack(run.region))
    except DecisionRefused as error:
        raise HTTPException(422, str(error))
    written["decision_at"] = (site.decision or {}).get("at")
    store.update_site(run_id, site_id, memo=written)
    return written


@router.get("/runs/{run_id}/sites/{site_id}/lens/{lens}")
def lens(run_id: str, site_id: str, lens: Literal["developer", "regulator"], user: User | None = Depends(optional_user),
         store: SitingStore = Depends(get_store)) -> dict:
    """The dossier's lens summary: the same evidence, written for a developer or for a regulator and community."""
    from app.runs.decide import lens_summary

    run = readable(store, run_id, user)
    site = store.get_site(run_id, site_id)
    if site is None or site.verdict is None:
        raise HTTPException(404, "No reviewed site with that id")
    cached = (getattr(site, "lens", None) or {}).get(lens)
    if cached:
        return {"lens": lens, "text": cached}
    text = lens_summary(site, lens)
    if not run.is_sample or run.owner == (user.uid if user else None):
        store.update_site(run_id, site_id, lens={**(getattr(site, "lens", None) or {}), lens: text})
    return {"lens": lens, "text": text}


class WhyBody(BaseModel):
    a: str
    b: str


@router.post("/runs/{run_id}/whynot")
def why_not(run_id: str, body: WhyBody, user: User | None = Depends(optional_user), store: SitingStore = Depends(get_store)) -> dict:
    """Why one site ranks above another: computed by code, explained in words by Gemini (screens §5)."""
    from app.runs.decide import DecisionRefused, ai_view, explain, why_rank

    run = readable(store, run_id, user)
    a, b = store.get_site(run_id, body.a), store.get_site(run_id, body.b)
    if a is None or b is None:
        raise HTTPException(404, "Unknown site")
    pack = get_pack(run.region)
    priorities = run.funnel.get("priorities") or pack.rules.default_priorities
    try:
        why = why_rank(a, b, pack.rules.measures, priorities)
    except DecisionRefused as error:
        raise HTTPException(422, str(error))
    why["ai"] = ai_view(a, b)  # the AI verdicts lead the explanation; code's ranking follows
    return {**why, "explanation": explain(why)}
