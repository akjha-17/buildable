"""Copy a build's draft pack files into regions/<name>/, to review as a git diff.

    python -m onboarding.pull maharashtra

Pulling is not publishing: the pack stays `status: draft` until checkpoint B and
stage 13. Reviewing the diff, then committing it, is how a person takes
responsibility for what the build produced.
"""

import argparse
import shutil
import sys

from app.regions import REGIONS_DIR
from app.store import REPO
from onboarding import geo

PACK_FILES = [
    "boundary.geojson",
    "protected_areas.geojson",
    "esz/osm_esz_unverified.geojson",
    "substations.csv",
    "parcels.geojson",
    "parcel_facts.json",
    "water_basins.geojson",
    "heat_grid.json",
    "layers/*.json",  # stage 10
    "build_report.json",  # stage 12, then 13: the app's "How this region was built" drawer
    "REVIEW.md",  # stage 12: the checklist signed at checkpoint B
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.pull", description=__doc__.split("\n\n")[0])
    parser.add_argument("region")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    draft = REPO / ".build" / args.region / "draft"
    pack = REGIONS_DIR / args.region
    if not (pack / "region.yaml").exists():
        print(f"No region '{args.region}'", file=sys.stderr)
        return 2
    missing = []
    names = []
    for entry in PACK_FILES:
        found = sorted(p.relative_to(draft).as_posix() for p in draft.glob(entry)) if "*" in entry else [entry]
        names += found or [entry]
    for name in names:
        source, target = draft / name, pack / name
        if not source.exists():
            missing.append(name)
            continue
        same = geo.file_sha256(source) == geo.file_sha256(target)
        if not same:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        print(f"{'unchanged' if same else 'copied   '}  {name:<34} {source.stat().st_size / 1e6:6.1f} MB")
    if missing:
        print(f"\nNot built yet, so not copied: {', '.join(missing)}")
    print(f"\nReview it: git diff --stat -- regions/{args.region}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
