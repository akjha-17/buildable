"""Sign off a checkpoint.

    python -m onboarding.approve <region> recipe --by "Your Name"                    checkpoint A
    python -m onboarding.approve <region> pack --by "Your Name" --documents all     checkpoint B
    python -m onboarding.approve <region> pack --by "Your Name" --documents id1,id2 (only these; the rest rejected)

Read the file first (recipe.yaml; REVIEW.md for the pack). Approving says a person
checked it; the job only verifies that someone did.
"""

import argparse
import sys

import yaml

from app.regions import REGIONS_DIR
from app.store import REPO
from onboarding.approvals import APPROVABLE, approve, approve_pack


def drafts_for(region: str, pack_dir) -> list[dict]:
    """The draft documents stage 7 wrote: in the build's draft folder, or next to the pack (a remote pack)."""
    for path in (REPO / ".build" / region / "draft" / "sources.draft.yaml", pack_dir / "sources.draft.yaml"):
        if path.exists():
            return yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.approve", description=__doc__.split("\n\n")[0])
    parser.add_argument("region")
    parser.add_argument("what", choices=sorted(APPROVABLE))
    parser.add_argument("--by", required=True, help="your name, recorded with the approval")
    parser.add_argument("--documents", help="pack only: 'all', 'none', or comma-separated draft ids to approve")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from app.packs import cache_dir

    # Maharashtra's pack is in git; a region defined from a place name is in the pack cache (D35).
    pack_dir = REGIONS_DIR / args.region if (REGIONS_DIR / args.region / "region.yaml").exists() else cache_dir() / args.region

    if args.what == "pack":
        drafts = drafts_for(args.region, pack_dir)
        if args.documents is None:
            parser.error("--documents is required for the pack: all, none, or the draft ids to approve")
        chosen = None if args.documents == "all" else [] if args.documents == "none" else [d.strip() for d in args.documents.split(",") if d.strip()]
        approval = approve_pack(pack_dir, drafts, chosen, args.by)
        count = len(drafts) if chosen is None else len(chosen)
        print(f"REVIEW.md approved by {approval.by} ({approval.sha256[:12]}); {count} of {len(drafts)} draft documents approved for search.")
    else:
        approval = approve(pack_dir, args.what, args.by)
        print(f"{APPROVABLE[args.what]} approved by {approval.by} ({approval.sha256[:12]}).")
    print(f"Continue the build: python -m onboarding.run {args.region} --resume")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
