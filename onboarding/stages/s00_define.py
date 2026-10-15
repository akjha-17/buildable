"""Stage 0, Define: a person writes the minimal region.yaml; code checks it."""

from onboarding.stages.base import StageContext, StageResult


def run(ctx: StageContext) -> StageResult:
    region = ctx.region_config()  # raises with the field's name if anything is missing
    if region.name != ctx.region:
        raise ValueError(f"region.yaml says name '{region.name}' but the folder is '{ctx.region}'")
    languages = ", ".join(region.languages)
    return StageResult(
        result=f"{region.label} ({region.country}) · languages {languages} · {region.status} v{region.version}",
        facts={"region": region.model_dump(include={"name", "label", "country", "languages", "bbox", "camera"})},
    )
