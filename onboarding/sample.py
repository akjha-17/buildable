"""Choose the build the admin view opens on: a real, finished region build anyone in the admin view sees first.

    python -m onboarding.sample 2026-10-18-ab12

It records the build and its region in config/sample_build, which GET /api/onboarding/config returns.
"""

import argparse
import sys

from app.docs_store import get_docs
from app.models import now
from app.store import run_store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.sample", description=__doc__.split("\n\n")[0])
    parser.add_argument("run_id")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run = run_store().get_run(args.run_id)
    if run is None:
        print(f"No build {args.run_id}", file=sys.stderr)
        return 2
    get_docs().set("config", "sample_build", {"region": run.region, "run_id": run.id, "chosen_on": now().isoformat()})
    print(f"Build {run.id} of {run.region} ({run.status}) is the one the admin view opens on now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
