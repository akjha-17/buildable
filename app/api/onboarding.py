"""Region builds, for the Build screen: read what a build is doing, and drive it locally.

Reading is open: a run record holds nothing private. The three actions (start,
continue, approve) exist only when SITING_LOCAL_ADMIN=1, which is set on a
developer's machine and never on the deployed service. In the cloud the same
actions will call the Cloud Run Admin API behind an admin sign-in.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.models import OnboardingRun
from app.regions import REGIONS_DIR
from app.store import REPO, LocalStore, RunStore
from onboarding.approvals import approval_for, approve, text_sha256
from onboarding.run import is_stale, new_run_id
from onboarding.stages import STAGES

router = APIRouter(prefix="/onboarding", tags=["onboarding"])

REGION = re.compile(r"^[a-z_]{1,40}$")
RUN_ID = re.compile(r"^[0-9a-z-]{4,40}$")


def get_store() -> RunStore:
    return LocalStore()


def get_regions_dir() -> Path:
    return REGIONS_DIR


def is_local_admin() -> bool:
    return os.environ.get("SITING_LOCAL_ADMIN") == "1"


def require_local_admin() -> None:
    if not is_local_admin():
        raise HTTPException(403, "Starting and approving builds is only available on a developer's machine")


def pack_dir(region: str, regions_dir: Path = Depends(get_regions_dir)) -> Path:
    if not REGION.match(region) or not (regions_dir / region / "region.yaml").exists():
        raise HTTPException(404, f"Unknown region: {region}")
    return regions_dir / region


def _summary(run: OnboardingRun) -> dict:
    return {**run.model_dump(mode="json"), "stale": is_stale(run)}


@router.get("/config")
def config(regions_dir: Path = Depends(get_regions_dir)) -> dict:
    regions = sorted(p.parent.name for p in regions_dir.glob("*/region.yaml"))
    return {"local_admin": is_local_admin(), "regions": regions}


@router.get("/stages")
def stages() -> list[dict]:
    """The plan every build follows, so the screen can show it before any build exists."""
    return [
        {"key": s.key, "number": s.number, "name": s.name, "kind": s.kind, "what": s.what, "built": s.run is not None}
        for s in STAGES
    ]


@router.get("/runs")
def list_runs(region: str | None = None, store: RunStore = Depends(get_store)) -> list[dict]:
    return [_summary(run) for run in store.list_runs(region)]


@router.get("/runs/{run_id}")
def get_run(run_id: str, after: int = Query(0, ge=0), store: RunStore = Depends(get_store)) -> dict:
    """One build: its run document, its stages in plan order, and the events after `after`.

    The screen calls this every second with the last event number it has, so
    each answer carries only what is new.
    """
    run = store.get_run(run_id) if RUN_ID.match(run_id) else None
    if run is None:
        raise HTTPException(404, f"Unknown build: {run_id}")
    by_key = {stage.key: stage for stage in store.list_stages(run_id)}
    return {
        "run": _summary(run),
        "stages": [by_key[key].model_dump(mode="json") for key in run.stage_keys if key in by_key],
        "events": [event.model_dump(mode="json") for event in store.list_events(run_id, after=after)],
    }


@router.get("/regions/{region}/recipe")
def get_recipe(pack: Path = Depends(pack_dir)) -> dict:
    path = pack / "recipe.yaml"
    if not path.exists():
        return {"exists": False, "text": None, "sha256": None, "approval": None}
    approval = approval_for(pack, "recipe")
    return {
        "exists": True,
        "text": path.read_text(encoding="utf-8"),
        "sha256": text_sha256(path),
        "approval": approval.model_dump(mode="json") if approval else None,
    }


class ApproveBody(BaseModel):
    by: str = Field(min_length=1, max_length=80)
    # The hash of the recipe the person was shown. If the file changed in the
    # meantime, they would be approving something they did not read.
    sha256: str


@router.post("/regions/{region}/approvals/recipe", dependencies=[Depends(require_local_admin)])
def approve_recipe(body: ApproveBody, pack: Path = Depends(pack_dir)) -> dict:
    path = pack / "recipe.yaml"
    if not path.exists():
        raise HTTPException(404, "This region has no recipe yet")
    if text_sha256(path) != body.sha256:
        raise HTTPException(409, "The recipe changed since it was shown. Read it again, then approve.")
    try:
        return approve(pack, "recipe", body.by).model_dump(mode="json")
    except ValueError as error:
        raise HTTPException(422, str(error))


class StartBody(BaseModel):
    region: str
    resume: str | None = None  # a stopped build to continue; None starts a new one
    force: bool = False
    refresh_osm: bool = False


@router.post("/runs", status_code=202, dependencies=[Depends(require_local_admin)])
def start_run(
    body: StartBody, store: RunStore = Depends(get_store), regions_dir: Path = Depends(get_regions_dir)
) -> dict:
    """Start the job as its own process, the way Cloud Run will run it as its own container.

    The job does not depend on this API staying up; they only share the store.
    """
    pack_dir(body.region, regions_dir)
    for run in store.list_runs(body.region):
        if run.status == "running" and not is_stale(run):
            raise HTTPException(409, f"A build of {body.region} is already running: {run.id}")

    command = [sys.executable, "-m", "onboarding.run", body.region]
    if body.resume:
        existing = store.get_run(body.resume) if RUN_ID.match(body.resume) else None
        if existing is None or existing.region != body.region:
            raise HTTPException(404, f"Unknown build: {body.resume}")
        run_id = existing.id
        command += ["--resume", run_id]
    else:
        run_id = new_run_id()
        command += ["--run-id", run_id]
    command += ["--force"] * body.force + ["--refresh-osm"] * body.refresh_osm

    log_path = REPO / ".runs" / "logs" / f"{run_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log:
        # Its own process group, so stopping the API does not stop the job.
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        process = subprocess.Popen(
            command, cwd=REPO, stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
            start_new_session=os.name != "nt",
        )

    # Answer once the job has shown up in the store, or has already ended.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and process.poll() is None:
        run = store.get_run(run_id)
        if run and run.status == "running":
            break
        time.sleep(0.1)
    if store.get_run(run_id) is None or process.poll() == 2:  # 2 = the runner refused to start
        tail = log_path.read_text(encoding="utf-8", errors="replace")[-800:]
        raise HTTPException(500, f"The job did not start. Its log ends: {tail}")
    return {"run_id": run_id}
