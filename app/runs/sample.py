"""Choose the public sample run (D21): a real, finished run anyone can open without signing in.

    python -m app.runs.sample 20261017-ab12cd

It marks the run `is_sample: true` (reads then need no sign-in; it stays
read-only for everyone) and records it in config/sample_run, which
GET /api/runs/sample returns. The run it replaces stops being a sample, so
only one run ever carries the flag.
"""

import argparse
import sys

from app.docs_store import get_docs
from app.models import now
from app.runs.store import FirestoreSitingStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.runs.sample", description=__doc__.split("\n\n")[0])
    parser.add_argument("run_id")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    store = FirestoreSitingStore()
    run = store.get_run(args.run_id)
    if run is None:
        print(f"No run {args.run_id}", file=sys.stderr)
        return 2
    docs = get_docs()
    for old in store.list_runs():
        if old.is_sample and old.id != run.id:
            store.update_run(old.id, is_sample=False)
            print(f"Run {old.id} is no longer a sample.")
    store.update_run(run.id, is_sample=True)
    docs.set("config", "sample_run", {"run_id": run.id, "chosen_on": now().isoformat()})
    print(f"Run {run.id} ({run.status}) is the public sample now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
