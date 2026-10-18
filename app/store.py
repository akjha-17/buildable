"""Where run records live.

A run record is three kinds of document, the same shape Firestore will hold
(architecture section 8.2):

    onboarding_runs/{runId}                  one run document
    onboarding_runs/{runId}/stages/{key}     one document per stage
    onboarding_runs/{runId}/events/{seq}     append-only events

LocalStore keeps them as files under .runs/, so a build can be run and watched
on a laptop with no cloud project. The job writes; the API reads. A Firestore
store with the same methods replaces it when the job moves to Cloud Run.
"""

import json
import os
import threading
import time
from pathlib import Path
from typing import Protocol

from app.models import OnboardingRun, RunEvent, StageRecord, now

REPO = Path(__file__).resolve().parents[1]


class RunStore(Protocol):
    def create_run(self, run: OnboardingRun) -> None: ...
    def update_run(self, run_id: str, **fields) -> OnboardingRun: ...
    def touch(self, run_id: str) -> None: ...
    def get_run(self, run_id: str) -> OnboardingRun | None: ...
    def list_runs(self, region: str | None = None) -> list[OnboardingRun]: ...
    def put_stage(self, run_id: str, stage: StageRecord) -> None: ...
    def list_stages(self, run_id: str) -> list[StageRecord]: ...
    def append_event(self, run_id: str, event: RunEvent) -> RunEvent: ...
    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]: ...


class LocalStore:
    def __init__(self, root: Path | None = None, collection: str = "onboarding_runs"):
        root = root or Path(os.environ.get("SITING_RUNS_DIR") or REPO / ".runs")
        self.dir = root / collection
        self._lock = threading.Lock()  # the job's heartbeat thread writes too
        self._next_seq: dict[str, int] = {}

    # -- run document --

    def create_run(self, run: OnboardingRun) -> None:
        (self.dir / run.id / "stages").mkdir(parents=True, exist_ok=True)
        with self._lock:
            _write_json(self.dir / run.id / "run.json", run.model_dump_json(indent=2))

    def update_run(self, run_id: str, **fields) -> OnboardingRun:
        with self._lock:
            run = self._read_run(run_id)
            if run is None:
                raise KeyError(run_id)
            run = run.model_copy(update={**fields, "updated_at": now()})
            _write_json(self.dir / run_id / "run.json", run.model_dump_json(indent=2))
            return run

    def touch(self, run_id: str) -> None:
        self.update_run(run_id)

    def get_run(self, run_id: str) -> OnboardingRun | None:
        return self._read_run(run_id)

    def list_runs(self, region: str | None = None) -> list[OnboardingRun]:
        if not self.dir.exists():
            return []
        runs = [self._read_run(p.name) for p in self.dir.iterdir() if p.is_dir()]
        runs = [r for r in runs if r and (region is None or r.region == region)]
        return sorted(runs, key=lambda r: r.created_at, reverse=True)

    def _read_run(self, run_id: str) -> OnboardingRun | None:
        text = _read_text(self.dir / run_id / "run.json")
        return OnboardingRun.model_validate_json(text) if text else None

    # -- stage documents --

    def put_stage(self, run_id: str, stage: StageRecord) -> None:
        with self._lock:
            path = self.dir / run_id / "stages" / f"{stage.key}.json"
            _write_json(path, stage.model_dump_json(indent=2))

    def list_stages(self, run_id: str) -> list[StageRecord]:
        folder = self.dir / run_id / "stages"
        texts = [_read_text(p) for p in folder.glob("*.json")] if folder.exists() else []
        return [StageRecord.model_validate_json(t) for t in texts if t]

    # -- events --

    def append_event(self, run_id: str, event: RunEvent) -> RunEvent:
        path = self.dir / run_id / "events.jsonl"
        with self._lock:
            if run_id not in self._next_seq:  # a resumed run continues the numbering
                self._next_seq[run_id] = len(self.list_events(run_id)) + 1
            event = event.model_copy(update={"seq": self._next_seq[run_id]})
            self._next_seq[run_id] += 1
            with path.open("a", encoding="utf-8") as f:
                f.write(event.model_dump_json() + "\n")
        return event

    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]:
        text = _read_text(self.dir / run_id / "events.jsonl") or ""
        events = []
        for line in text.splitlines():
            try:
                event = RunEvent.model_validate_json(line)
            except ValueError:
                continue  # a line the job is still writing; the next read gets it
            if event.seq > after:
                events.append(event)
        return events


class FirestoreRunStore:
    """The same three kinds of document in Firestore, for the deployed API and the Cloud Run Job (D30)."""

    def __init__(self, project: str | None = None, collection: str = "onboarding_runs"):
        from google.cloud import firestore

        self._db = firestore.Client(project=project)
        self._collection = collection
        self._lock = threading.Lock()
        self._next_seq: dict[str, int] = {}

    def _run(self, run_id: str):
        return self._db.collection(self._collection).document(run_id)

    def create_run(self, run: OnboardingRun) -> None:
        self._run(run.id).set(run.model_dump(mode="json"))

    def update_run(self, run_id: str, **fields) -> OnboardingRun:
        run = self.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        run = OnboardingRun.model_validate({**run.model_dump(), **fields, "updated_at": now()})
        self._run(run_id).set(run.model_dump(mode="json"))
        return run

    def touch(self, run_id: str) -> None:
        """Only the heartbeat's time: a full write could undo a Stop the API wrote a moment earlier."""
        self._run(run_id).update({"updated_at": now().isoformat()})

    def get_run(self, run_id: str) -> OnboardingRun | None:
        snapshot = self._run(run_id).get()
        return OnboardingRun.model_validate(snapshot.to_dict()) if snapshot.exists else None

    def list_runs(self, region: str | None = None) -> list[OnboardingRun]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self._db.collection(self._collection)
        if region:
            query = query.where(filter=FieldFilter("region", "==", region))
        runs = [OnboardingRun.model_validate(d.to_dict()) for d in query.limit(200).stream()]
        return sorted(runs, key=lambda r: r.created_at, reverse=True)

    def put_stage(self, run_id: str, stage: StageRecord) -> None:
        self._run(run_id).collection("stages").document(stage.key).set(stage.model_dump(mode="json"))

    def list_stages(self, run_id: str) -> list[StageRecord]:
        return [StageRecord.model_validate(d.to_dict()) for d in self._run(run_id).collection("stages").stream()]

    def append_event(self, run_id: str, event: RunEvent) -> RunEvent:
        events = self._run(run_id).collection("events")
        with self._lock:
            if run_id not in self._next_seq:  # a resumed run continues the numbering
                last = list(events.order_by("seq", direction="DESCENDING").limit(1).stream())
                self._next_seq[run_id] = (last[0].to_dict()["seq"] + 1) if last else 1
            event = event.model_copy(update={"seq": self._next_seq[run_id]})
            self._next_seq[run_id] += 1
        events.document(f"{event.seq:06d}").set(event.model_dump(mode="json"))
        return event

    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self._run(run_id).collection("events").where(filter=FieldFilter("seq", ">", after)).order_by("seq")
        return [RunEvent.model_validate(d.to_dict()) for d in query.stream()]


def run_store() -> "RunStore":
    """Where onboarding run records live: Firestore when SITING_RUN_STORE=firestore (deployed, the job), else files."""
    return FirestoreRunStore() if os.environ.get("SITING_RUN_STORE") == "firestore" else LocalStore()


def _write_json(path: Path, text: str) -> None:
    """Write to a temporary file, then swap it in, so a reader never sees half a file."""
    tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    _retry(lambda: os.replace(tmp, path))


def _read_text(path: Path) -> str | None:
    try:
        return _retry(lambda: path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _retry(action, attempts: int = 20):
    # On Windows a file can't be replaced while another process has it open, and
    # the reader can lose the same race. Both clear within milliseconds.
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.01)
