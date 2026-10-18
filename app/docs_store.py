"""Small shared records the API keeps beside the runs, in Firestore (or memory, in tests).

    region_requests/{id}     a user asked for a region with no pack (D5); the admin view lists them
    region_gaps/{id}         "no evidence found" from a review; the region's next build searches for it
    usage/{uid}:{day}        how many siting runs and region builds someone started today (D42)
    config/sample_run        which run the public sample is (D21)
"""

from __future__ import annotations

import os
import secrets
import threading
from functools import lru_cache
from typing import Any, Protocol

from app.models import now


class LimitReached(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class DocStore(Protocol):
    def add(self, collection: str, doc: dict) -> str: ...
    def set(self, collection: str, doc_id: str, doc: dict) -> None: ...
    def get(self, collection: str, doc_id: str) -> dict | None: ...
    def update(self, collection: str, doc_id: str, fields: dict) -> None: ...
    def list(self, collection: str, where: dict | None = None, limit: int = 200) -> list[dict]: ...
    def consume(self, counters: list[tuple[str, str, int]]) -> None: ...


def new_id() -> str:
    return f"{now():%Y%m%d}-{secrets.token_hex(3)}"


class FirestoreDocStore:
    def __init__(self, project: str | None = None):
        from google.cloud import firestore

        self._db = firestore.Client(project=project)

    def add(self, collection: str, doc: dict) -> str:
        doc_id = doc.get("id") or new_id()
        self._db.collection(collection).document(doc_id).set({**doc, "id": doc_id})
        return doc_id

    def set(self, collection: str, doc_id: str, doc: dict) -> None:
        self._db.collection(collection).document(doc_id).set(doc)

    def get(self, collection: str, doc_id: str) -> dict | None:
        snapshot = self._db.collection(collection).document(doc_id).get()
        return snapshot.to_dict() if snapshot.exists else None

    def update(self, collection: str, doc_id: str, fields: dict) -> None:
        self._db.collection(collection).document(doc_id).set(fields, merge=True)

    def list(self, collection: str, where: dict | None = None, limit: int = 200) -> list[dict]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        query = self._db.collection(collection)
        for field, value in (where or {}).items():
            query = query.where(filter=FieldFilter(field, "==", value))
        docs = [d.to_dict() for d in query.limit(limit).stream()]
        return sorted(docs, key=lambda d: str(d.get("created_at", "")), reverse=True)

    def consume(self, counters: list[tuple[str, str, int]]) -> None:
        """Add one to each (doc id, field) counter, all or none, refusing if any would pass its limit."""
        from google.cloud import firestore

        refs = {(doc_id, field): self._db.collection("usage").document(doc_id) for doc_id, field, _ in counters}

        @firestore.transactional
        def run(transaction):
            current = {}
            for (doc_id, field), ref in refs.items():
                snapshot = ref.get(transaction=transaction)
                current[(doc_id, field)] = int((snapshot.to_dict() or {}).get(field, 0)) if snapshot.exists else 0
            for doc_id, field, limit in counters:
                if current[(doc_id, field)] >= limit:
                    raise LimitReached(_limit_message(doc_id, field, limit))
            for (doc_id, field), ref in refs.items():
                transaction.set(ref, {field: current[(doc_id, field)] + 1, "updated_at": now()}, merge=True)

        run(self._db.transaction())


class MemoryDocStore:
    def __init__(self):
        self.collections: dict[str, dict[str, dict]] = {}
        self._lock = threading.Lock()

    def add(self, collection: str, doc: dict) -> str:
        doc_id = doc.get("id") or new_id()
        self.set(collection, doc_id, {**doc, "id": doc_id})
        return doc_id

    def set(self, collection: str, doc_id: str, doc: dict) -> None:
        with self._lock:
            self.collections.setdefault(collection, {})[doc_id] = dict(doc)

    def get(self, collection: str, doc_id: str) -> dict | None:
        doc = self.collections.get(collection, {}).get(doc_id)
        return dict(doc) if doc else None

    def update(self, collection: str, doc_id: str, fields: dict) -> None:
        with self._lock:
            self.collections.setdefault(collection, {}).setdefault(doc_id, {}).update(fields)

    def list(self, collection: str, where: dict | None = None, limit: int = 200) -> list[dict]:
        docs = [d for d in self.collections.get(collection, {}).values() if all(d.get(k) == v for k, v in (where or {}).items())]
        return sorted(docs, key=lambda d: str(d.get("created_at", "")), reverse=True)[:limit]

    def consume(self, counters: list[tuple[str, str, int]]) -> None:
        with self._lock:
            usage = self.collections.setdefault("usage", {})
            for doc_id, field, limit in counters:
                if int(usage.get(doc_id, {}).get(field, 0)) >= limit:
                    raise LimitReached(_limit_message(doc_id, field, limit))
            for doc_id, field, _ in counters:
                usage.setdefault(doc_id, {})[field] = int(usage.get(doc_id, {}).get(field, 0)) + 1


def _limit_message(doc_id: str, field: str, limit: int) -> str:
    what = field.replace("_", " ")
    who = "everyone together" if doc_id.startswith("_all") else "each person"
    return f"Today's limit is reached: {limit} {what} a day for {who}. It resets at midnight UTC."


@lru_cache
def _store() -> DocStore:
    return MemoryDocStore() if os.environ.get("SITING_STORE") == "memory" else FirestoreDocStore()


def get_docs() -> DocStore:
    return _store()


# ---- daily limits (D42) -------------------------------------------------------------


def limits() -> dict[str, int]:
    """The hackathon's caps; each can be changed with an environment variable, no code change."""
    def number(name: str, default: int) -> int:
        return int(os.environ.get(name, default))

    return {
        "siting_runs_per_user": number("LIMIT_SITING_RUNS_PER_USER", 5),
        "siting_runs_per_day": number("LIMIT_SITING_RUNS_PER_DAY", 40),  # across everyone: anonymous ids are easy to renew (D47)
        "region_builds_per_user": number("LIMIT_REGION_BUILDS_PER_USER", 2),
        "region_builds_per_day": number("LIMIT_REGION_BUILDS_PER_DAY", 6),
        "region_builds_at_once": number("LIMIT_REGION_BUILDS_AT_ONCE", 2),
    }


def consume(docs: DocStore, uid: str, kind: str) -> None:
    """Count one siting run or region build against today's limits, or raise LimitReached."""
    if os.environ.get("SITING_LOCAL_ADMIN") == "1":
        return  # a developer's own machine has no limits
    day = f"{now():%Y-%m-%d}"
    caps = limits()
    if kind == "siting_runs":
        docs.consume([
            (f"{uid}:{day}", "siting_runs", caps["siting_runs_per_user"]),
            (f"_all:{day}", "siting_runs", caps["siting_runs_per_day"]),
        ])
    elif kind == "region_builds":
        docs.consume([
            (f"{uid}:{day}", "region_builds", caps["region_builds_per_user"]),
            (f"_all:{day}", "region_builds", caps["region_builds_per_day"]),
        ])
    else:
        raise ValueError(kind)


def used_today(docs: DocStore, uid: str) -> dict[str, Any]:
    day = f"{now():%Y-%m-%d}"
    mine = docs.get("usage", f"{uid}:{day}") or {}
    everyone = docs.get("usage", f"_all:{day}") or {}
    caps = limits()
    return {
        "day": day,
        "siting_runs": {"used": int(mine.get("siting_runs", 0)), "limit": caps["siting_runs_per_user"]},
        "siting_runs_everyone": {"used": int(everyone.get("siting_runs", 0)), "limit": caps["siting_runs_per_day"]},
        "region_builds": {"used": int(mine.get("region_builds", 0)), "limit": caps["region_builds_per_user"]},
        "region_builds_everyone": {"used": int(everyone.get("region_builds", 0)), "limit": caps["region_builds_per_day"]},
        "region_builds_at_once": caps["region_builds_at_once"],
        "unlimited": os.environ.get("SITING_LOCAL_ADMIN") == "1",
    }
