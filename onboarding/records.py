"""Copy a build's run records from this machine to Firestore, so the deployed Build screen shows it.

    python -m onboarding.records copy 2026-10-16-f28a

Maharashtra's pack is built on a developer's machine (its files live in git), so
its build records are files under .runs/. Copying one build to Firestore lets the
admin view on the deployed site show how the finished pack was made: every stage,
every Earth Engine request, every agent's searches and saves (D24, D38). The
copy is exact: same ids, same event numbers.
"""

import argparse
import sys

from app.store import FirestoreRunStore, LocalStore


def copy(run_id: str) -> dict:
    source, target = LocalStore(), FirestoreRunStore()
    run = source.get_run(run_id)
    if run is None:
        raise KeyError(f"No build {run_id} on this machine")
    target.create_run(run)
    stages = source.list_stages(run_id)
    for stage in stages:
        target.put_stage(run_id, stage)
    events = source.list_events(run_id)
    collection = target._run(run_id).collection("events")
    for start in range(0, len(events), 400):  # Firestore takes at most 500 writes per batch
        batch = target._db.batch()
        for event in events[start:start + 400]:
            batch.set(collection.document(f"{event.seq:06d}"), event.model_dump(mode="json"))
        batch.commit()
    return {"run": run_id, "region": run.region, "status": run.status, "stages": len(stages), "events": len(events)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.records", description=__doc__.split("\n\n")[0])
    parser.add_argument("action", choices=["copy"])
    parser.add_argument("run_id")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(copy(args.run_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
