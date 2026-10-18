"""Checkpoint A: a person approves the recipe before anything is downloaded or built.

The stage does no work of its own. It checks that a sign-off exists and that it
is for the recipe as it stands now.
"""

from onboarding.approvals import approval_for
from onboarding.stages.base import CheckpointPending, StageContext, StageResult


def run(ctx: StageContext) -> StageResult:
    path = ctx.pack_dir / "recipe.yaml"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} does not exist. Stage 0 writes it and the scout (stage 1) adds the sources."
        )
    ctx.recipe()  # a recipe that does not parse can't be approved
    approval = approval_for(ctx.pack_dir, "recipe")
    if approval is None:
        raise CheckpointPending(
            "awaiting_recipe_approval",
            "Read the recipe, edit it if something is wrong, and approve it at checkpoint A on the Build screen",
        )
    return StageResult(
        result=f"Recipe approved by {approval.by} on {approval.on:%d %b %Y}",
        facts={"approved_by": approval.by, "approved_on": approval.on.isoformat(), "recipe_sha256": approval.sha256},
    )
