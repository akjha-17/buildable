"""Stage 11, Rules: check the person-written rules and assumptions before validation.

rules.yaml (hard rules, flags, measures) and assumptions.yaml (water-use factors,
heat settings) are written by a person, each rule citing its legal or technical
source. A new region starts from a template; this stage says so, and the person
reviews them at checkpoint B. Code checks they parse and that every rule cites a
source; it never invents a rule.
"""

import yaml

from app.models import RulesFile
from onboarding import geo
from onboarding.stages.base import StageContext, StageResult

TEMPLATE_MARK = "TEMPLATE"


def fingerprint(ctx: StageContext) -> dict:
    return {"stage": "s11-v1", "rules": geo.file_sha256(ctx.pack_dir / "rules.yaml"),
            "assumptions": geo.file_sha256(ctx.pack_dir / "assumptions.yaml")}


def run(ctx: StageContext) -> StageResult:
    rules_path, assumptions_path = ctx.pack_dir / "rules.yaml", ctx.pack_dir / "assumptions.yaml"
    for path in (rules_path, assumptions_path):
        if not path.exists():
            raise FileNotFoundError(f"{path.name} is missing: a person writes it (stage 11)")
    text = rules_path.read_text(encoding="utf-8")
    rules = RulesFile.model_validate(yaml.safe_load(text))
    unsourced = [r.id for r in rules.rules if not (r.source or "").strip()] + [f.id for f in rules.flags if not (f.source or "").strip()]
    if unsourced:
        raise ValueError(f"Every rule and flag must cite its source; these don't: {', '.join(unsourced)}")
    assumptions = yaml.safe_load(assumptions_path.read_text(encoding="utf-8")) or {}
    wue = assumptions.get("wue_l_per_kwh") or {}
    if not wue:
        raise ValueError("assumptions.yaml has no water-use factors (wue_l_per_kwh)")
    unverified = [k for k, v in wue.items() if isinstance(v, dict) and not v.get("verified")]
    template = text.lstrip().startswith(f"# {TEMPLATE_MARK}")
    if template:
        ctx.emit("warning", "These are template rules, not reviewed for this region: the person at checkpoint B reviews them",
                 level="headline")
    return StageResult(
        result=f"{len(rules.rules)} hard rules, {len(rules.flags)} flags, {len(rules.measures)} measures, each citing a source"
               + ("; template rules, not reviewed for this region" if template else "")
               + (f"; {len(unverified)} water-use factors unverified" if unverified else ""),
        facts={"rules": [{"id": r.id, "label": r.label} for r in rules.rules], "flags": [f.id for f in rules.flags],
               "measures": [m.id for m in rules.measures], "template": template, "unverified_factors": unverified,
               "heat": {k: assumptions.get(k) for k in ("heat_scenario", "heat_default_threshold_c", "heat_compared")}},
    )
