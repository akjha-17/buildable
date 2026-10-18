"""Checkpoint B: a person reviews the draft pack and approves the documents that may enter search.

Like checkpoint A, the stage does no work of its own: it checks that REVIEW.md
(written by stage 12) is signed as it stands. Signing it is also where the person
chooses which draft documents go into sources.yaml as approved (onboarding/approvals.py).
"""

import yaml

from onboarding.approvals import approval_for
from onboarding.stages.base import CheckpointPending, StageContext, StageResult


def run(ctx: StageContext) -> StageResult:
    if not (ctx.pack_dir / "REVIEW.md").exists():
        raise FileNotFoundError("REVIEW.md does not exist: stage 12 writes it")
    approval = approval_for(ctx.pack_dir, "pack")
    if approval is None:
        raise CheckpointPending(
            "awaiting_review",
            "Read the review, choose the documents that may enter search, and approve the pack at checkpoint B on the "
            "Build screen",
        )
    sources = yaml.safe_load((ctx.pack_dir / "sources.yaml").read_text(encoding="utf-8")) if (ctx.pack_dir / "sources.yaml").exists() else []
    approved = sum(1 for s in sources or [] if s.get("approved"))
    return StageResult(
        result=f"Pack reviewed by {approval.by} on {approval.on:%d %b %Y}: {approved} documents approved for search",
        facts={"approved_by": approval.by, "approved_on": approval.on.isoformat(), "review_sha256": approval.sha256, "documents_approved": approved},
    )
