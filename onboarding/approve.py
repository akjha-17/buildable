"""Sign off a checkpoint: python -m onboarding.approve <region> recipe --by "Your Name"

Read the file first. Approving says a person checked it; the job only verifies
that someone did.
"""

import argparse

from app.regions import REGIONS_DIR
from onboarding.approvals import APPROVABLE, approve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.approve", description=__doc__)
    parser.add_argument("region")
    parser.add_argument("what", choices=sorted(APPROVABLE))
    parser.add_argument("--by", required=True, help="your name, recorded with the approval")
    args = parser.parse_args(argv)

    approval = approve(REGIONS_DIR / args.region, args.what, args.by)
    print(f"{APPROVABLE[args.what]} approved by {approval.by} ({approval.sha256[:12]}).")
    print(f"Continue the build: python -m onboarding.run {args.region} --resume")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
