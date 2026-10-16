"""Siting runs: create one from a brief, screen it, read it back.

A run belongs to whoever created it; only they (and anyone, for the public
sample run) can read it.
"""

import os
from functools import lru_cache

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel

from app.auth import User, current_user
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


def readable(store: SitingStore, run_id: str, user: User) -> SitingRun:
    run = store.get_run(run_id)
    if run is None or not (run.is_sample or run.owner == user.uid):
        raise HTTPException(404, f"Unknown run: {run_id}")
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
        {k: v for k, v in r.model_dump(mode="json").items() if k in ("id", "status", "region", "brief", "funnel", "created_at")}
        for r in store.list_runs(user.uid)
    ]


@router.post("/runs/{run_id}/start", status_code=202)
def start(
    run_id: str,
    background: BackgroundTasks,
    review: bool = Query(True, description="Run the AI review after screening"),
    user: User = Depends(current_user),
    store: SitingStore = Depends(get_store),
) -> dict:
    """Screen now (under a second), answer 202, then review the shortlist in the background.

    The answer comes back before the review starts, so the browser never waits on
    the agents; the Pipeline screen follows them through the run's events.
    """
    run = readable(store, run_id, user)
    if run.status != "draft":
        raise HTTPException(409, f"This run has already started (it is {run.status})")
    missing = run.brief.missing()
    if missing:
        raise HTTPException(422, f"The brief still needs: {', '.join(missing)}")
    pack = get_pack(run.region)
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

    run = readable(store, run_id, user)
    site = store.get_site(run_id, site_id)
    if site is None or site.funnel_state != "shortlist":
        raise HTTPException(404, f"No shortlisted site {site_id}")
    if (site.review or {}).get("status") == "running":
        raise HTTPException(409, "This site is being reviewed right now")
    background.add_task(review_site, store, run_id, site, get_pack(run.region), run.brief.model_dump(), run.options, Usage())
    return {"queued": site_id}


@router.get("/runs/{run_id}")
def get_run(run_id: str, after: int = Query(0, ge=0), user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> dict:
    """The run and the events after `after`, for the Pipeline screen to ask once a second."""
    run = readable(store, run_id, user)
    return {"run": run.model_dump(mode="json"), "events": [e.model_dump(mode="json") for e in store.list_events(run_id, after)]}


@router.get("/runs/{run_id}/sites")
def list_sites(run_id: str, user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> list[dict]:
    readable(store, run_id, user)
    return [s.model_dump(mode="json") for s in store.list_sites(run_id)]


@router.get("/runs/{run_id}/sites/{site_id}")
def get_site(run_id: str, site_id: str, user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> dict:
    readable(store, run_id, user)
    site = store.get_site(run_id, site_id)
    if site is None:
        raise HTTPException(404, f"Unknown site: {site_id}")
    return site.model_dump(mode="json")
