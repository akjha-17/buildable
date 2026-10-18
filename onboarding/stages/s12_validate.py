"""Stage 12, Validate: the blocking checks, the review checklist, and the build report.

Blocking checks stop the build: a missing file, parcels without facts, a recipe
nobody approved, a map with no layers. Everything else is written into REVIEW.md
for the person at checkpoint B: the rules (template or written for the region),
the unverified assumptions, every draft document with the support check's verdict,
the named projects, the gaps. build_report.json is what the app's "How this region
was built" drawer shows (D24).
"""

import json

import yaml

from onboarding.approvals import approval_for
from onboarding.report import build_report
from onboarding.stages.base import StageContext, StageResult

REQUIRED = ["boundary.geojson", "protected_areas.geojson", "substations.csv", "parcels.geojson", "parcel_facts.json", "layers/index.json"]
PACK_FILES = ["region.yaml", "recipe.yaml", "rules.yaml", "assumptions.yaml"]


def run(ctx: StageContext) -> StageResult:
    draft, pack = ctx.draft_dir, ctx.pack_dir
    problems = [f"{name} is missing (stage that writes it has not run)" for name in REQUIRED if not (draft / name).exists()]
    problems += [f"{name} is missing from the pack" for name in PACK_FILES if not (pack / name).exists()]
    recipe_approval = approval_for(pack, "recipe")
    if recipe_approval is None:
        problems.append("The recipe is not approved as it stands (checkpoint A)")
    facts = json.loads((draft / "parcel_facts.json").read_text(encoding="utf-8")) if (draft / "parcel_facts.json").exists() else {}
    parcels = json.loads((draft / "parcels.geojson").read_text(encoding="utf-8"))["features"] if (draft / "parcels.geojson").exists() else []
    missing_facts = [p["properties"]["id"] for p in parcels if p["properties"]["id"] not in facts.get("parcels", {})]
    if missing_facts:
        problems.append(f"{len(missing_facts)} parcels have no facts")
    layers = json.loads((draft / "layers" / "index.json").read_text(encoding="utf-8")) if (draft / "layers" / "index.json").exists() else {}
    if (draft / "layers" / "index.json").exists() and not layers.get("layers"):
        problems.append("The map has no layers")
    if problems:
        raise ValueError("Blocking checks failed: " + "; ".join(problems))

    warnings = []
    with_heat = sum(1 for f in facts.get("parcels", {}).values() if f.get("heat"))
    if with_heat < len(parcels):
        warnings.append(f"{len(parcels) - with_heat} parcels have no heat")
    rules_text = (pack / "rules.yaml").read_text(encoding="utf-8")
    template_rules = rules_text.lstrip().startswith("# TEMPLATE")
    if template_rules:
        warnings.append("The rules are the template's, not reviewed for this region")
    drafts = yaml.safe_load((draft / "sources.draft.yaml").read_text(encoding="utf-8")) if (draft / "sources.draft.yaml").exists() else []
    drafts = drafts or []
    sources = yaml.safe_load((pack / "sources.yaml").read_text(encoding="utf-8")) if (pack / "sources.yaml").exists() else []
    sources = sources or []
    known = {s["id"] for s in sources}
    new_drafts = [d for d in drafts if d["id"] not in known]
    if not sources and not drafts:
        warnings.append("No documents at all: the run-time agents would find no evidence")
    for w in warnings:
        ctx.emit("warning", w, level="headline")

    report = build_report(ctx)
    report["validation"] = {"blocking": "all passed", "warnings": warnings}
    report_path = draft / "build_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    config = ctx.region_config()
    review = _review_md(config, report, recipe_approval, rules_text, template_rules, new_drafts, sources, warnings, ctx)
    review_path = draft / "REVIEW.md"
    review_path.write_text(review, encoding="utf-8")
    (pack / "REVIEW.md").write_text(review, encoding="utf-8")  # the checklist a person signs at checkpoint B
    return StageResult(
        result=f"All blocking checks passed; {len(warnings)} warnings. {len(new_drafts)} draft documents and "
               f"{sum(1 for s in sources if s.get('approved'))} approved ones for the person at checkpoint B",
        outputs=[report_path, review_path],
        facts={"warnings": warnings, "drafts_to_review": len(new_drafts), "documents_approved": sum(1 for s in sources if s.get("approved")),
               "counts": report["counts"]},
    )


def _review_md(config, report, recipe_approval, rules_text, template_rules, drafts, sources, warnings, ctx) -> str:
    rules = yaml.safe_load(rules_text)
    precedents_path = ctx.draft_dir / "precedents.draft.csv"
    precedents = precedents_path.read_text(encoding="utf-8").splitlines()[1:] if precedents_path.exists() else []
    counts = report["counts"]
    lines = [
        f"# Review: {config.label} pack",
        "",
        f"Build {report.get('run_id')}. Status {config.status}, version {config.version}. Approving this file is checkpoint B:",
        "it records who reviewed the pack and which draft documents may enter search. Edit nothing here by hand.",
        "",
        "## Blocking checks (code)",
        "",
        "All passed: every pack file exists, every parcel has facts, the recipe is approved, the map has layers.",
        "",
        "## What to look at",
        "",
        f"- [ ] **Recipe**: approved by {recipe_approval.by} on {recipe_approval.on:%d %b %Y}." if recipe_approval else "- [ ] **Recipe**: not approved",
        f"- [ ] **Rules** ({'template rules, not reviewed for this region' if template_rules else 'written for this region'}):",
    ]
    lines += [f"    - {r['id']} {r['label']}: excludes if {r['fact']} {r['excludes_if']}. Source: {' '.join(str(r['source']).split())[:160]}" for r in rules.get("rules", [])]
    lines += [
        f"- [ ] **Counts**: {counts.get('parcels')} parcels, {counts.get('protected_areas')} protected areas, "
        f"{counts.get('substations')} substations of 220 kV+, {counts.get('layers')} map layers over {counts.get('hexagons')} hexagons.",
        f"- [ ] **Warnings**: {'; '.join(warnings) if warnings else 'none'}.",
        f"- [ ] **Documents**: {len(drafts)} drafts below; approve the ones that may enter search. "
        f"{sum(1 for s in sources if s.get('approved'))} are approved already.",
        "",
        "## Draft documents",
        "",
        "| id | Title | Issuer | Status | Corpus | Where | Support check | Found by |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for d in drafts:
        flags = ", ".join(d.get("support_flags") or []) or "ok"
        lines.append(f"| {d['id']} | [{d['title']}]({d['url']}) | {d.get('issuer')} | {d.get('status')} | {d.get('corpus')} | "
                     f"{d.get('district')} | {'⚠ contradicted: ' + flags if flags != 'ok' else 'ok'} | {d.get('found_by')} |")
    if not drafts:
        lines.append("| — | No new drafts | | | | | | |")
    proposals_path = ctx.draft_dir / "rule_proposals.yaml"
    proposals = (yaml.safe_load(proposals_path.read_text(encoding="utf-8")) or []) if proposals_path.exists() else []
    lines += ["", "## Rule proposals from the scout (never applied by code: a person edits rules.yaml)", ""]
    lines += [f"- {p['rule']} ({p.get('threshold')} {p.get('unit')}): \"{p['quote']}\" ({p['source_url']})" for p in proposals] or ["- none"]
    lines += ["", "## Named projects (context only, never candidates)", ""]
    lines += [f"- {row}" for row in precedents] or ["- none found"]
    gaps = report.get("gaps") or []
    lines += ["", "## Gaps reported by siting runs", ""] + ([f"- {g.get('corpus')}, {g.get('district')}: {g.get('gap')}" for g in gaps[:10]] or ["- none"])
    lines += ["", "To approve: on the Build screen, or `python -m onboarding.approve <region> pack --by \"Name\" --documents all`.", ""]
    return "\n".join(lines)
