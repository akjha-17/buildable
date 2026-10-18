"""Region builds, for the Build screen (the admin view): read every build, start one, sign its checkpoints.

Hackathon scope (D34-D36, D42, D43): any signed-in user in the admin view may
define a region from a state and a country, start its build, and sign its
checkpoints, within daily limits; everyone in the admin view sees every build.
On this machine (SITING_LOCAL_ADMIN=1) a build is a separate process; deployed,
it is an execution of the Cloud Run Job `onboard`. Reading is open on a laptop and
needs sign-in when SITING_REQUIRE_SIGNIN=1 (the deployed service).
"""

import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path

import yaml
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.auth import User, google_user, optional_user
from app.docs_store import DocStore, LimitReached, consume, get_docs, limits, used_today
from app.models import OnboardingRun, RunEvent, now
from app.regions import REGIONS_DIR
from app.store import REPO, RunStore
from onboarding.approvals import approval_for, approve, approve_pack, text_sha256
from onboarding.run import is_stale, new_run_id
from onboarding.stages import STAGES

router = APIRouter(prefix="/onboarding", tags=["onboarding"])

REGION = re.compile(r"^[a-z_]{1,40}$")
RUN_ID = re.compile(r"^[0-9a-z-]{4,40}$")
QUEUED_FOR = timedelta(minutes=10)  # a queued build whose container never came up


def job_name() -> str | None:
    """The Cloud Run Job builds run as (e.g. "onboard"): set on the deployed API, unset on a laptop."""
    return os.environ.get("ONBOARDING_JOB") or None


def get_store() -> RunStore:
    from app.store import run_store

    return run_store()


def get_regions_dir() -> Path:
    return REGIONS_DIR


def is_local_admin() -> bool:
    return os.environ.get("SITING_LOCAL_ADMIN") == "1"


def reader(authorization: str | None = Header(default=None)) -> User | None:
    """Who is reading: anyone on a laptop; a signed-in user on the deployed service (D36)."""
    user = optional_user(authorization)
    if (user is None or user.anonymous) and os.environ.get("SITING_REQUIRE_SIGNIN") == "1":
        raise HTTPException(401, "Sign in with Google to see region builds")
    return user


def pack_dir(region: str, regions_dir: Path = Depends(get_regions_dir)) -> Path:
    """A region's pack folder: in git, or the local copy of a judge-defined one."""
    if not REGION.match(region):
        raise HTTPException(404, f"Unknown region: {region}")
    if (regions_dir / region / "region.yaml").exists():
        return regions_dir / region
    if regions_dir != REGIONS_DIR:  # a test's own folder: nothing else to look in
        raise HTTPException(404, f"Unknown region: {region}")
    from app.packs import pack_dir as located

    return located(region)


def _remote(region: str) -> bool:
    from onboarding import cloud

    return cloud.remote(region)


def _summary(run: OnboardingRun) -> dict:
    # Queued since it was asked for (a continued build was created long ago): a container that never came up.
    stuck = run.status == "queued" and now() - run.updated_at > QUEUED_FOR
    return {**run.model_dump(mode="json"), "stale": is_stale(run) or stuck}


@router.get("/config")
def config(regions_dir: Path = Depends(get_regions_dir), user: User | None = Depends(reader), docs: DocStore = Depends(get_docs)) -> dict:
    from app.packs import list_packs

    regions = {p.parent.name for p in regions_dir.glob("*/region.yaml")}
    if regions_dir == REGIONS_DIR:
        regions |= set(list_packs())
    try:  # the build the admin view opens on, chosen with `python -m onboarding.sample`
        sample = docs.get("config", "sample_build")
    except Exception:
        sample = None
    return {
        "sample_build": sample,
        "local_admin": is_local_admin(),
        "signed_in": user is not None,
        "can_act": user is not None and not user.anonymous,  # any Google-signed-in user in the admin view (D34, D47)
        "where": "Cloud Run Job" if job_name() else "this machine",
        "regions": sorted(regions),
        "limits": used_today(docs, user.uid) if user else limits(),
    }


@router.get("/stages")
def stages() -> list[dict]:
    """The plan every build follows, so the screen can show it before any build exists."""
    return [
        {"key": s.key, "number": s.number, "name": s.name, "kind": s.kind, "what": s.what, "built": s.run is not None}
        for s in STAGES
    ]


@router.get("/runs")
def list_runs(region: str | None = None, store: RunStore = Depends(get_store), user: User | None = Depends(reader)) -> list[dict]:
    """Every build, whoever started it (D36), newest first."""
    return [_summary(run) for run in store.list_runs(region)]


@router.get("/runs/{run_id}")
def get_run(run_id: str, after: int = Query(0, ge=0), store: RunStore = Depends(get_store), user: User | None = Depends(reader)) -> dict:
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


SHOWN_BYTES = 400_000  # larger files are listed, not shown
TEXT_KINDS = {".yaml", ".yml", ".csv", ".md", ".json", ".geojson", ".txt", ".jsonl"}


@router.get("/runs/{run_id}/outputs")
def read_output(run_id: str, path: str = Query(min_length=1, max_length=200), store: RunStore = Depends(get_store),
                regions_dir: Path = Depends(get_regions_dir), user: User | None = Depends(reader)) -> dict:
    """One file a build wrote, read-only, for the Build screen: from this machine's draft folder, else the pack
    (in git, or the copy in Cloud Storage). Large files are described, not sent."""
    import json

    run = store.get_run(run_id) if RUN_ID.match(run_id) else None
    if run is None:
        raise HTTPException(404, f"Unknown build: {run_id}")
    relative = Path(path)
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(404, "Not a file of this build")
    if not any(path == o.path for stage in store.list_stages(run_id) for o in stage.outputs):
        raise HTTPException(404, "This build did not write that file")
    found = None
    for base in (REPO / ".build" / run.region / "draft", pack_dir(run.region, regions_dir)):
        candidate = (base / relative).resolve()
        if candidate.is_relative_to(base.resolve()) and candidate.is_file():
            found = candidate
            break
    if found is None:
        return {"path": path, "found": False, "bytes": None, "text": None,
                "note": "Kept only on the machine that ran this build, not with the pack."}
    size = found.stat().st_size
    if found.suffix.lower() not in TEXT_KINDS:
        return {"path": path, "found": True, "bytes": size, "text": None, "note": "Not a text file."}
    if size > SHOWN_BYTES:
        return {"path": path, "found": True, "bytes": size, "text": None,
                "note": f"Too large to show here ({size / 1e6:.1f} MB). It is part of the pack the siting app reads."}
    text = found.read_text(encoding="utf-8", errors="replace")
    if found.suffix.lower() in (".json", ".geojson") and size < 120_000:
        try:  # one-line JSON reads better indented
            text = json.dumps(json.loads(text), indent=1, ensure_ascii=False)
        except ValueError:
            pass
    return {"path": path, "found": True, "bytes": size, "text": text, "note": None}


@router.get("/regions/{region}/recipe")
def get_recipe(pack: Path = Depends(pack_dir), user: User | None = Depends(reader)) -> dict:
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
    # The hash of the file the person was shown. If it changed in the meantime,
    # they would be approving something they did not read.
    sha256: str


@router.post("/regions/{region}/approvals/recipe")
def approve_recipe(region: str, body: ApproveBody, user: User = Depends(google_user), pack: Path = Depends(pack_dir)) -> dict:
    """Checkpoint A, signed by the person in the admin view (D34, D43)."""
    path = pack / "recipe.yaml"
    if not path.exists():
        raise HTTPException(404, "This region has no recipe yet")
    if text_sha256(path) != body.sha256:
        raise HTTPException(409, "The recipe changed since it was shown. Read it again, then approve.")
    try:
        approval = approve(pack, "recipe", body.by)
    except ValueError as error:
        raise HTTPException(422, str(error))
    if _remote(region):
        from app import pack_store

        pack_store.upload(region, {"approvals.yaml": pack / "approvals.yaml"})
    return approval.model_dump(mode="json")


def _drafts(region: str, pack: Path) -> list[dict]:
    for path in (REPO / ".build" / region / "draft" / "sources.draft.yaml", pack / "sources.draft.yaml"):
        if path.exists():
            return yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return []


@router.get("/regions/{region}/review")
def get_review(region: str, pack: Path = Depends(pack_dir), user: User | None = Depends(reader)) -> dict:
    """Checkpoint B: REVIEW.md, its fingerprint, and the draft documents to approve or not."""
    path = pack / "REVIEW.md"
    sources = yaml.safe_load((pack / "sources.yaml").read_text(encoding="utf-8")) if (pack / "sources.yaml").exists() else []
    known = {s["id"] for s in sources or []}
    drafts = [d for d in _drafts(region, pack) if d["id"] not in known]
    approval = approval_for(pack, "pack")
    return {
        "exists": path.exists(),
        "text": path.read_text(encoding="utf-8") if path.exists() else None,
        "sha256": text_sha256(path) if path.exists() else None,
        "approval": approval.model_dump(mode="json") if approval else None,
        "drafts": [{k: d.get(k) for k in ("id", "title", "issuer", "date", "status", "corpus", "district", "language", "url",
                                            "found_by", "found_query", "why", "support_flags")} for d in drafts],
        "approved_documents": sum(1 for s in sources or [] if s.get("approved")),
    }


class PackApproval(ApproveBody):
    documents: list[str] | None = None  # the draft ids that may enter search; None = all of them


@router.post("/regions/{region}/approvals/pack")
def approve_review(region: str, body: PackApproval, user: User = Depends(google_user), pack: Path = Depends(pack_dir)) -> dict:
    """Checkpoint B (D43): the chosen drafts become approved sources, the rest rejected, then REVIEW.md is signed."""
    path = pack / "REVIEW.md"
    if not path.exists():
        raise HTTPException(404, "This build has not written REVIEW.md yet (stage 12)")
    if text_sha256(path) != body.sha256:
        raise HTTPException(409, "REVIEW.md changed since it was shown. Read it again, then approve.")
    try:
        approval = approve_pack(pack, _drafts(region, pack), body.documents, body.by)
    except ValueError as error:
        raise HTTPException(422, str(error))
    if _remote(region):
        from app import pack_store

        pack_store.upload(region, {"approvals.yaml": pack / "approvals.yaml", "sources.yaml": pack / "sources.yaml"})
    return approval.model_dump(mode="json")


@router.post("/runs/{run_id}/stop")
def stop_run(run_id: str, user: User = Depends(google_user), store: RunStore = Depends(get_store)) -> dict:
    """Stop a build. A working job ends itself within seconds (its heartbeat sees the request); a build that is
    queued, waiting for a person or no longer answering is marked stopped at once. Either way it can be continued."""
    run = store.get_run(run_id) if RUN_ID.match(run_id) else None
    if run is None:
        raise HTTPException(404, f"Unknown build: {run_id}")
    if run.status in ("done", "partial", "failed", "stopped"):
        raise HTTPException(409, "This build has already ended")
    who = user.name or user.email or user.uid
    working = run.status == "running" and not _summary(run)["stale"]
    if working:
        store.update_run(run_id, stop_requested=True, stopped_by=who)
        return {"status": "stopping", "run_id": run_id}
    if run.status == "queued" and run.execution:
        try:  # the container may not be up yet; cancel it so it never starts
            from google.cloud import run_v2

            run_v2.ExecutionsClient().cancel_execution(name=run.execution)
        except Exception:
            pass  # the job checks the request when it starts, and ends there
    for stage in store.list_stages(run_id):
        if stage.status in ("running", "waiting"):
            store.put_stage(run_id, stage.model_copy(update={"status": "stopped", "finished_at": now(), "result": f"Stopped by {who}"}))
    store.update_run(run_id, status="stopped", stop_requested=True, stopped_by=who, waiting_for=None, finished_at=now())
    store.append_event(run_id, RunEvent(kind="stage", level="headline",
                                        summary=f"Build stopped by {who}. Continue it to pick up where it stopped."))
    return {"status": "stopped", "run_id": run_id}


# The files a person may read and edit in the admin view: what the checkpoints sign and what stage 11 writes.
EDITABLE = {"recipe.yaml": "recipe", "rules.yaml": "rules", "assumptions.yaml": "assumptions"}


def _editable(region: str, pack: Path, user: User | None, store: RunStore) -> tuple[bool, str | None]:
    if user is None or user.anonymous:
        if not is_local_admin():
            return False, "Sign in with Google to edit"
    # A running build holds its own copy of the pack and writes it back after each stage, which would undo an edit
    # made meanwhile. Edits wait until it stops for a person (a checkpoint) or ends.
    if any(r.status in ("running", "queued") and not _summary(r)["stale"] for r in store.list_runs(region)):
        return False, "A build of this region is running and writes these files: edit them when it stops at a checkpoint"
    config = yaml.safe_load((pack / "region.yaml").read_text(encoding="utf-8")) or {}
    if config.get("status") == "published" and not is_local_admin():
        return False, "A published pack is read-only here: a new build makes the next version"
    return True, None


@router.get("/regions/{region}/files/{name}")
def read_file(region: str, name: str, pack: Path = Depends(pack_dir), user: User | None = Depends(reader),
              store: RunStore = Depends(get_store)) -> dict:
    if name not in EDITABLE:
        raise HTTPException(404, f"Not an editable file: {name}")
    path = pack / name
    editable, why_not = _editable(region, pack, user, store)
    return {
        "name": name,
        "exists": path.exists(),
        "text": path.read_text(encoding="utf-8") if path.exists() else "",
        "sha256": text_sha256(path) if path.exists() else None,
        "editable": editable,
        "why_not": why_not,
    }


class FileBody(BaseModel):
    text: str = Field(max_length=200_000)
    sha256: str | None = None  # the version the person edited; refused if the file changed since


def _check(name: str, text: str) -> None:
    """A saved file must still be one the build can read: valid YAML, and the recipe and rules in their shape."""
    from app.models import Recipe, RulesFile

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise HTTPException(422, f"Not valid YAML: {str(error)[:300]}")
    if not isinstance(data, dict):
        raise HTTPException(422, "The file must be a YAML mapping (keys and values)")
    model = {"recipe.yaml": Recipe, "rules.yaml": RulesFile}.get(name)
    if model:
        try:
            model.model_validate(data)
        except ValueError as error:
            raise HTTPException(422, f"{name} does not have the shape the build reads: {str(error)[:400]}")


@router.put("/regions/{region}/files/{name}")
def save_file(region: str, name: str, body: FileBody, user: User = Depends(google_user), pack: Path = Depends(pack_dir),
              store: RunStore = Depends(get_store)) -> dict:
    """Save an edit. Any sign-off on the file no longer counts: the approval is of the file as it was."""
    if name not in EDITABLE:
        raise HTTPException(404, f"Not an editable file: {name}")
    editable, why_not = _editable(region, pack, user, store)
    if not editable:
        raise HTTPException(403, why_not)
    path = pack / name
    if path.exists() and body.sha256 and text_sha256(path) != body.sha256:
        raise HTTPException(409, f"{name} changed since you opened it. Reload it, then make your edit again.")
    _check(name, body.text)
    path.write_text(body.text.replace("\r\n", "\n"), encoding="utf-8")
    if _remote(region):
        from app import pack_store

        pack_store.upload(region, {name: path})
    return {"name": name, "sha256": text_sha256(path), "saved_by": user.name or user.email or user.uid}


class NewRegion(BaseModel):
    state: str = Field(min_length=2, max_length=100)
    country: str = Field(min_length=2, max_length=100)
    request_id: str | None = None  # a user's region request this answers (D5)


@router.post("/regions", status_code=201)
def define_region(body: NewRegion, user: User = Depends(google_user), docs: DocStore = Depends(get_docs)) -> dict:
    """Define a region from a state and a country (D35): code writes region.yaml and a draft recipe."""
    from app import pack_store
    from app.packs import cache_dir
    from onboarding.define import CannotDefine, define

    by = user.name or user.email or user.uid
    try:
        if pack_store.bucket_name():
            with tempfile.TemporaryDirectory() as tmp:
                result = define(body.state, body.country, by, Path(tmp), body.request_id)
                pack_store.upload_folder(result["region"], Path(tmp) / result["region"], "pack")
            pack_store.sync_remote_pack(result["region"])
        else:
            result = define(body.state, body.country, by, cache_dir(), body.request_id)
    except CannotDefine as error:
        raise HTTPException(422, str(error))
    if body.request_id:
        docs.update("region_requests", body.request_id, {"region": result["region"], "status": "defined"})
    return result


class StartBody(BaseModel):
    region: str
    resume: str | None = None  # a stopped build to continue; None starts a new one
    force: bool = False
    refresh_osm: bool = False
    request_id: str | None = None


def _launch_local(region: str, run_id: str, command_args: list[str], store: RunStore) -> None:
    """The job as its own process, the way Cloud Run runs it as its own container."""
    command = [sys.executable, "-m", "onboarding.run", region, *command_args]
    log_path = REPO / ".runs" / "logs" / f"{run_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log:
        # Its own process group, so stopping the API does not stop the job.
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        process = subprocess.Popen(command, cwd=REPO, stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
                                   start_new_session=os.name != "nt")
    # Answer once the job has shown up in the store as running, or has already ended.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and process.poll() is None:
        run = store.get_run(run_id)
        if run and run.status == "running":
            return
        time.sleep(0.1)
    if store.get_run(run_id) is None or process.poll() == 2:  # 2 = the runner refused to start
        tail = log_path.read_text(encoding="utf-8", errors="replace")[-800:]
        raise HTTPException(500, f"The job did not start. Its log ends: {tail}")


def _launch_cloud(region: str, command_args: list[str]) -> str:
    """An execution of the Cloud Run Job, with this build's arguments."""
    from google.cloud import run_v2

    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "aibuilder2026")
    location = os.environ.get("ONBOARDING_JOB_REGION", "asia-south1")
    overrides = run_v2.RunJobRequest.Overrides(container_overrides=[
        run_v2.RunJobRequest.Overrides.ContainerOverride(args=[region, *command_args])
    ])
    operation = run_v2.JobsClient().run_job(request=run_v2.RunJobRequest(
        name=f"projects/{project}/locations/{location}/jobs/{job_name()}", overrides=overrides))
    return getattr(operation.metadata, "name", "") or ""


@router.post("/runs", status_code=202)
def start_run(body: StartBody, user: User = Depends(google_user), store: RunStore = Depends(get_store),
              regions_dir: Path = Depends(get_regions_dir), docs: DocStore = Depends(get_docs)) -> dict:
    """Start or continue a build, within the limits (D42). The job never depends on this API staying up."""
    pack_dir(body.region, regions_dir)
    if not is_local_admin() and not job_name():
        raise HTTPException(403, "Starting builds needs a developer's machine or the deployed onboarding job")
    if job_name() and not is_local_admin() and (regions_dir / body.region / "region.yaml").exists():
        # A pack kept in git (Maharashtra) is rebuilt on a developer's machine: a job's copy would be thrown away
        # when its container stops, and publishing would load the live pack's documents into search again.
        raise HTTPException(409, "This pack is kept in the repository and rebuilt on a developer's machine, so its builds are "
                                 "read-only here. Build a new region to see a build run.")
    for run in store.list_runs(body.region):
        if run.status in ("running", "queued") and not _summary(run)["stale"]:
            raise HTTPException(409, f"A build of {body.region} is already running: {run.id}")
    active = [r for r in store.list_runs() if r.status in ("running", "queued") and not _summary(r)["stale"]]
    at_once = limits()["region_builds_at_once"]
    if len(active) >= at_once and not is_local_admin():
        raise HTTPException(429, f"{len(active)} builds are running already; at most {at_once} at once. Try again when one finishes.")

    if body.resume:
        existing = store.get_run(body.resume) if RUN_ID.match(body.resume) else None
        if existing is None or existing.region != body.region:
            raise HTTPException(404, f"Unknown build: {body.resume}")
        run_id, command_args = existing.id, ["--resume", existing.id]
        resumed_from = (existing.status, existing.waiting_for)
        # Queued at once: until the job's container comes up a second press would start a second copy.
        store.update_run(run_id, status="queued", waiting_for=None, stop_requested=False, finished_at=None)
    else:
        try:
            consume(docs, user.uid, "region_builds")  # continuing a build is not a new one
        except LimitReached as error:
            raise HTTPException(429, error.message)
        run_id = new_run_id()
        command_args = ["--run-id", run_id]
        store.create_run(OnboardingRun(id=run_id, region=body.region, status="queued", started_by=user.uid,
                                       started_by_name=user.name or user.email, stage_keys=[s.key for s in STAGES]))
    command_args += ["--force"] * body.force + ["--refresh-osm"] * body.refresh_osm

    try:
        if job_name():
            execution = _launch_cloud(body.region, command_args)
            if execution:
                store.update_run(run_id, execution=execution, where="Cloud Run Job")
        else:
            _launch_local(body.region, run_id, command_args, store)
            execution = "this machine"
    except Exception:
        if body.resume:  # nothing started: the build stays where it was
            store.update_run(run_id, status=resumed_from[0], waiting_for=resumed_from[1])
        raise
    if body.request_id:
        docs.update("region_requests", body.request_id, {"status": "building", "build_run_id": run_id, "region": body.region})
    return {"run_id": run_id, "where": "Cloud Run Job" if job_name() else "this machine", "execution": execution}
