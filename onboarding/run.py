"""The stage runner: builds a region pack, one stage at a time.

    python -m onboarding.run maharashtra                 a new build, every stage
    python -m onboarding.run maharashtra --resume        continue the last stopped build
    python -m onboarding.run maharashtra --from-stage 2  a new build, starting at stage 2
    python -m onboarding.run maharashtra --stage 2       one stage only (development)
    python -m onboarding.run maharashtra --force         ignore the skip-if-unchanged check
    python -m onboarding.run maharashtra --refresh-osm   take a new OpenStreetMap snapshot

The runner knows nothing about maps or documents. It runs stages in order,
records what each did (app/store.py), stops at a checkpoint until a person signs
off, and skips a stage whose inputs have not changed since it last ran.

Exit code 0 when the build finished or stopped at a checkpoint, which is a
normal stop. Exit code 1 when a stage failed.
"""

import argparse
import hashlib
import json
import secrets
import sys
import threading
import time
import traceback
from datetime import timedelta
from pathlib import Path
from typing import Any

from app.models import OnboardingRun, OutputFile, RunEvent, StageRecord, now
from app.regions import REGIONS_DIR
from app.store import REPO, LocalStore, RunStore
from onboarding.stages import STAGES, find
from onboarding.stages.base import CheckpointPending, Stage, StageContext

HEARTBEAT_SECONDS = 5
# A running build that has not written for this long has probably died.
STALE_AFTER = timedelta(seconds=30)
FINISHED = ("done", "skipped", "not_built")


class BuildAlreadyRunning(RuntimeError):
    pass


def is_stale(run: OnboardingRun) -> bool:
    return run.status == "running" and now() - run.updated_at > STALE_AFTER


def new_run_id() -> str:
    return f"{now():%Y-%m-%d}-{secrets.token_hex(2)}"


def execute(
    region: str,
    *,
    store: RunStore | None = None,
    stages: list[Stage] = STAGES,
    run_id: str | None = None,
    resume: str | None = None,
    only: str | None = None,
    from_stage: str | None = None,
    force: bool = False,
    options: dict[str, Any] | None = None,
    args: list[str] | None = None,
    regions_dir: Path = REGIONS_DIR,
    work_root: Path | None = None,
) -> OnboardingRun:
    store = store or LocalStore()
    pack_dir = regions_dir / region
    if not (pack_dir / "region.yaml").exists():
        raise FileNotFoundError(f"No region '{region}': {pack_dir / 'region.yaml'} does not exist")
    work_dir = (work_root or REPO / ".build") / region
    work_dir.mkdir(parents=True, exist_ok=True)

    # The draft folder and the state file belong to the region, so one build at a time.
    for other in store.list_runs(region):
        if other.status == "running" and not is_stale(other):
            raise BuildAlreadyRunning(f"A build of {region} is already running: {other.id}")

    if resume:
        run = store.get_run(resume)
        if run is None or run.region != region:
            raise KeyError(f"No build '{resume}' for {region}")
        records = {record.key: record for record in store.list_stages(run.id)}
        first = next((s.key for s in stages if records[s.key].status not in FINISHED), None)
        selected = _from(stages, first) if first else []
        run = store.update_run(run.id, status="running", waiting_for=None, finished_at=None)
    else:
        if only:
            selected = [find(only, stages)]
        elif from_stage:
            selected = _from(stages, find(from_stage, stages).key)
        else:
            selected = list(stages)
        run = OnboardingRun(id=run_id or new_run_id(), region=region, args=args or [], stage_keys=[s.key for s in stages])
        store.create_run(run)
        records = {}
        for stage in stages:
            records[stage.key] = _blank_record(stage, will_run=stage in selected)
            store.put_stage(run.id, records[stage.key])

    state_path = work_dir / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}

    def emit_for(stage_key: str | None):
        def emit(kind: str, summary: str, level: str = "detail", **detail: Any) -> None:
            event = store.append_event(
                run.id, RunEvent(stage=stage_key, kind=kind, level=level, summary=summary, detail=detail)
            )
            print(f"{event.ts.astimezone():%H:%M:%S}  {stage_key or 'run':<5} {kind:<10} {summary}", flush=True)

        return emit

    emit_run = emit_for(None)
    emit_run("stage", f"Build {run.id} of {region} {'resumed' if resume else 'started'}", level="headline")
    heartbeat = _Heartbeat(store, run.id)
    heartbeat.start()
    status, waiting_for = "running", None
    try:
        for stage in selected:
            record = records[stage.key]
            if stage.run is None:
                continue  # already recorded as not built
            emit = emit_for(stage.key)
            ctx = StageContext(region, pack_dir, work_dir, emit, options or {})

            inputs_hash = _hash(stage.fingerprint(ctx)) if stage.fingerprint else None
            previous = state.get(stage.key)
            forced = force or any(ctx.options.get(option) for option in stage.forced_by)
            if inputs_hash and not forced and _still_valid(previous, inputs_hash, ctx.draft_dir):
                record = record.model_copy(update={
                    "status": "skipped",
                    "result": f"Unchanged since build {previous['run_id']}: {previous['result']}",
                    "inputs_hash": inputs_hash,
                    "outputs": [OutputFile(**output) for output in previous["outputs"]],
                    "facts": previous["facts"],
                })
                records[stage.key] = record
                store.put_stage(run.id, record)
                emit("stage", f"{stage.name}: skipped, inputs unchanged since build {previous['run_id']}", level="headline")
                continue

            record = record.model_copy(update={"status": "running", "started_at": now(), "error": None, "result": None})
            store.put_stage(run.id, record)
            emit("stage", f"{stage.name}: started")
            started = time.monotonic()
            try:
                result = stage.run(ctx)
            except CheckpointPending as checkpoint:
                record = record.model_copy(update={"status": "waiting", "result": "Stopped here until a person approves"})
                store.put_stage(run.id, record)
                emit("checkpoint", f"{stage.name}: waiting. {checkpoint.waiting_for}", level="headline")
                status, waiting_for = checkpoint.run_status, checkpoint.waiting_for
                break
            except Exception as error:  # a stage failure is recorded, never swallowed
                record = record.model_copy(update={
                    "status": "failed",
                    "finished_at": now(),
                    "seconds": round(time.monotonic() - started, 1),
                    "error": f"{type(error).__name__}: {error}",
                })
                store.put_stage(run.id, record)
                emit("error", f"{stage.name} failed: {error}", level="headline", traceback=traceback.format_exc())
                status = "failed"
                break

            outputs = [_output_file(path, ctx.draft_dir) for path in result.outputs]
            # A stage can produce one of its own inputs (stage 2 downloads the snapshot
            # it then reads), so the hash kept for next time is taken after it ran.
            inputs_hash = _hash(stage.fingerprint(ctx)) if stage.fingerprint else None
            record = record.model_copy(update={
                "status": "done",
                "result": result.result,
                "finished_at": now(),
                "seconds": round(time.monotonic() - started, 1),
                "inputs_hash": inputs_hash,
                "outputs": outputs,
                "facts": result.facts,
            })
            records[stage.key] = record
            store.put_stage(run.id, record)
            emit("stage", f"{stage.name}: {result.result}", level="headline")
            if inputs_hash:
                state[stage.key] = {
                    "inputs_hash": inputs_hash,
                    "outputs": [o.model_dump() for o in outputs],
                    "result": result.result,
                    "facts": result.facts,
                    "run_id": run.id,
                }
                state_path.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
        else:
            complete = all(records[s.key].status in ("done", "skipped") for s in stages)
            status = "done" if complete else "partial"
    finally:
        heartbeat.stop()

    finished = status in ("done", "partial", "failed")
    run = store.update_run(run.id, status=status, waiting_for=waiting_for, finished_at=now() if finished else None)
    emit_run("stage", _closing_line(run, stages), level="headline")
    return run


def _from(stages: list[Stage], key: str) -> list[Stage]:
    keys = [s.key for s in stages]
    return stages[keys.index(key):]


def _blank_record(stage: Stage, will_run: bool) -> StageRecord:
    record = StageRecord(key=stage.key, number=stage.number, name=stage.name, kind=stage.kind, what=stage.what)
    if stage.run is None:
        return record.model_copy(update={"status": "not_built", "result": "Not built yet"})
    if not will_run:
        return record.model_copy(update={"result": "Not part of this build"})
    return record


def _hash(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _output_file(path: Path, draft_dir: Path) -> OutputFile:
    return OutputFile(path=path.relative_to(draft_dir).as_posix(), sha256=_file_sha256(path), bytes=path.stat().st_size)


def _still_valid(previous: dict | None, inputs_hash: str, draft_dir: Path) -> bool:
    """Same inputs as last time, and the files it wrote are still there, untouched."""
    if not previous or previous["inputs_hash"] != inputs_hash:
        return False
    for output in previous["outputs"]:
        path = draft_dir / output["path"]
        if not path.exists() or _file_sha256(path) != output["sha256"]:
            return False
    return True


def _closing_line(run: OnboardingRun, stages: list[Stage]) -> str:
    if run.status == "failed":
        return f"Build {run.id} failed. Fix the cause, then: python -m onboarding.run {run.region} --resume"
    if run.status.startswith("awaiting"):
        return f"Build {run.id} stopped at a checkpoint and is waiting for a person"
    if run.status == "partial":
        missing = ", ".join(s.number for s in stages if s.run is None) or "none"
        return f"Build {run.id} ran what it was asked to. Stages not built yet: {missing}"
    return f"Build {run.id} finished"


class _Heartbeat:
    """Touches the run document every few seconds, so a reader can tell a working job from a dead one."""

    def __init__(self, store: RunStore, run_id: str):
        self._store, self._run_id = store, run_id
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._beat, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def _beat(self) -> None:
        while not self._stop.wait(HEARTBEAT_SECONDS):
            self._store.update_run(self._run_id)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.run", description=__doc__.split("\n\n")[0])
    parser.add_argument("region")
    parser.add_argument("--stage", help="run only this stage, e.g. 2")
    parser.add_argument("--from-stage", help="start at this stage, e.g. 2 or A")
    parser.add_argument("--resume", nargs="?", const="latest", help="continue a stopped build (default: the latest)")
    parser.add_argument("--force", action="store_true", help="run stages even if their inputs are unchanged")
    parser.add_argument("--refresh-osm", action="store_true", help="download a new OpenStreetMap snapshot")
    parser.add_argument("--run-id", help="use this id for a new build")
    args = parser.parse_args(argv)
    if sum(bool(x) for x in (args.stage, args.from_stage, args.resume)) > 1:
        parser.error("use only one of --stage, --from-stage and --resume")
    # Place names are not ASCII; a Windows console would otherwise crash on them.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    store = LocalStore()
    resume = args.resume
    if resume == "latest":
        stopped = [r for r in store.list_runs(args.region) if r.status != "done" and (r.status != "running" or is_stale(r))]
        if not stopped:
            parser.error(f"no stopped build of {args.region} to resume")
        resume = stopped[0].id
    try:
        run = execute(
            args.region,
            store=store,
            run_id=args.run_id,
            resume=resume,
            only=args.stage,
            from_stage=args.from_stage,
            force=args.force,
            options={"refresh_osm": args.refresh_osm},
            args=list(argv if argv is not None else sys.argv[1:]),
        )
    except (BuildAlreadyRunning, FileNotFoundError, KeyError) as error:
        print(f"Can't start: {error}", file=sys.stderr)
        return 2
    return 1 if run.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
