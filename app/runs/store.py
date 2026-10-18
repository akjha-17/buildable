"""Where siting runs live: Firestore, laid out as architecture §8.2.

    runs/{runId}                    the run: brief, status, funnel counts, stages
    runs/{runId}/sites/{siteId}     one site record per candidate
    runs/{runId}/events/{seq}       append-only events, numbered

The API writes with its own identity (on a laptop, yours). Browsers never write.
MemorySitingStore has the same methods, for tests.
"""

import threading
from typing import Protocol

from app.models import RunEvent, SiteRecord, SitingRun, now


class SitingStore(Protocol):
    def create_run(self, run: SitingRun) -> None: ...
    def update_run(self, run_id: str, **fields) -> SitingRun: ...
    def get_run(self, run_id: str) -> SitingRun | None: ...
    def list_runs(self, owner: str | None = None, limit: int = 200) -> list[SitingRun]: ...  # None: everyone's
    def put_sites(self, run_id: str, sites: list[SiteRecord]) -> None: ...
    def update_site(self, run_id: str, site_id: str, **fields) -> None: ...
    def list_sites(self, run_id: str) -> list[SiteRecord]: ...
    def get_site(self, run_id: str, site_id: str) -> SiteRecord | None: ...
    def append_event(self, run_id: str, event: RunEvent) -> RunEvent: ...
    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]: ...


class FirestoreSitingStore:
    def __init__(self, project: str | None = None):
        from google.cloud import firestore

        self._db = firestore.Client(project=project)
        self._lock = threading.Lock()
        self._next_seq: dict[str, int] = {}

    def _run(self, run_id: str):
        return self._db.collection("runs").document(run_id)

    def create_run(self, run: SitingRun) -> None:
        self._run(run.id).set(run.model_dump(mode="json"))

    def update_run(self, run_id: str, **fields) -> SitingRun:
        from app.models import SitingRun as Model

        run = self.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        run = Model.model_validate({**run.model_dump(), **fields, "updated_at": now()})
        self._run(run_id).set(run.model_dump(mode="json"))
        return run

    def get_run(self, run_id: str) -> SitingRun | None:
        snapshot = self._run(run_id).get()
        return SitingRun.model_validate(snapshot.to_dict()) if snapshot.exists else None

    def list_runs(self, owner: str | None = None, limit: int = 200) -> list[SitingRun]:
        from google.cloud import firestore
        from google.cloud.firestore_v1.base_query import FieldFilter

        runs = self._db.collection("runs")
        if owner is not None:
            docs = runs.where(filter=FieldFilter("owner", "==", owner)).stream()
        else:
            docs = runs.order_by("created_at", direction=firestore.Query.DESCENDING).limit(limit).stream()
        found = [SitingRun.model_validate(d.to_dict()) for d in docs]
        return sorted(found, key=lambda r: r.created_at, reverse=True)[:limit]

    def put_sites(self, run_id: str, sites: list[SiteRecord]) -> None:
        sites_ref = self._run(run_id).collection("sites")
        for start in range(0, len(sites), 400):  # Firestore takes at most 500 writes per batch
            batch = self._db.batch()
            for site in sites[start : start + 400]:
                batch.set(sites_ref.document(site.id), site.model_dump(mode="json"))
            batch.commit()

    def update_site(self, run_id: str, site_id: str, **fields) -> None:
        self._run(run_id).collection("sites").document(site_id).update(fields)

    def list_sites(self, run_id: str) -> list[SiteRecord]:
        docs = self._run(run_id).collection("sites").stream()
        return sorted((SiteRecord.model_validate(d.to_dict()) for d in docs), key=lambda s: s.id)

    def get_site(self, run_id: str, site_id: str) -> SiteRecord | None:
        snapshot = self._run(run_id).collection("sites").document(site_id).get()
        return SiteRecord.model_validate(snapshot.to_dict()) if snapshot.exists else None

    def append_event(self, run_id: str, event: RunEvent) -> RunEvent:
        events = self._run(run_id).collection("events")
        with self._lock:
            if run_id not in self._next_seq:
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


class MemorySitingStore:
    """The same methods, in memory: for tests and for trying the API without a cloud project."""

    def __init__(self):
        self.runs: dict[str, dict] = {}
        self.sites: dict[str, dict[str, dict]] = {}
        self.events: dict[str, list[dict]] = {}
        self._lock = threading.Lock()

    def create_run(self, run: SitingRun) -> None:
        self.runs[run.id] = run.model_dump(mode="json")

    def update_run(self, run_id: str, **fields) -> SitingRun:
        with self._lock:
            run = SitingRun.model_validate({**SitingRun.model_validate(self.runs[run_id]).model_dump(), **fields, "updated_at": now()})
            self.runs[run_id] = run.model_dump(mode="json")
            return run

    def get_run(self, run_id: str) -> SitingRun | None:
        return SitingRun.model_validate(self.runs[run_id]) if run_id in self.runs else None

    def list_runs(self, owner: str | None = None, limit: int = 200) -> list[SitingRun]:
        runs = [SitingRun.model_validate(r) for r in self.runs.values() if owner is None or r["owner"] == owner]
        return sorted(runs, key=lambda r: r.created_at, reverse=True)[:limit]

    def put_sites(self, run_id: str, sites: list[SiteRecord]) -> None:
        self.sites.setdefault(run_id, {}).update({s.id: s.model_dump(mode="json") for s in sites})

    def update_site(self, run_id: str, site_id: str, **fields) -> None:
        self.sites[run_id][site_id].update(fields)

    def list_sites(self, run_id: str) -> list[SiteRecord]:
        return [SiteRecord.model_validate(s) for _, s in sorted(self.sites.get(run_id, {}).items())]

    def get_site(self, run_id: str, site_id: str) -> SiteRecord | None:
        site = self.sites.get(run_id, {}).get(site_id)
        return SiteRecord.model_validate(site) if site else None

    def append_event(self, run_id: str, event: RunEvent) -> RunEvent:
        with self._lock:
            log = self.events.setdefault(run_id, [])
            event = event.model_copy(update={"seq": len(log) + 1})
            log.append(event.model_dump(mode="json"))
        return event

    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]:
        return [RunEvent.model_validate(e) for e in self.events.get(run_id, []) if e["seq"] > after]
