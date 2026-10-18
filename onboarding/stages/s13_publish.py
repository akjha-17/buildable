"""Stage 13, Publish: approved documents into search, then the pack's standing changes.

- The documents a person approved at checkpoint B are loaded into the region's
  Vertex AI Search index (onboarding/corpus.py); nothing unapproved goes in.
- A pack in git (Maharashtra) becomes `published` and its version goes up by one:
  the siting app runs briefs against published packs.
- A judge-built pack (D43) stays `draft`, labelled "approved by <judge>, not
  reviewed by the team"; a siting run may still use it, labelled draft (D44).
"""

import hashlib
import json
import re

import yaml

from app.models import now
from onboarding.approvals import approval_for
from onboarding.stages.base import StageContext, StageResult


def fingerprint(ctx: StageContext) -> dict:
    sources = yaml.safe_load((ctx.pack_dir / "sources.yaml").read_text(encoding="utf-8")) if (ctx.pack_dir / "sources.yaml").exists() else []
    approved = sorted((s["id"], s.get("sha256")) for s in sources or [] if s.get("approved"))
    approval = approval_for(ctx.pack_dir, "pack")
    return {"stage": "s13-v1", "approved": hashlib.sha256(json.dumps(approved).encode()).hexdigest(),
            "review": approval.sha256 if approval else None}


def run(ctx: StageContext) -> StageResult:
    from onboarding import corpus

    approval = approval_for(ctx.pack_dir, "pack")
    if approval is None:
        raise ValueError("Checkpoint B is not approved for the pack as it stands: publishing refuses without it")
    ctx.emit("progress", "Loading the approved documents into search (Vertex AI Search: parsing and splitting takes a few minutes)",
             level="headline")
    loaded = corpus.load(ctx.region, ctx.pack_dir, ctx.work_dir / "documents", say=lambda m: ctx.emit("progress", m))
    if loaded.get("errors"):
        ctx.emit("warning", f"Search import reported {len(loaded['errors'])} errors: {loaded['errors'][0]}", level="headline")

    path = ctx.pack_dir / "region.yaml"
    text = path.read_text(encoding="utf-8")
    config = yaml.safe_load(text)
    version = int(config.get("version") or 0) + 1
    judge_built = config.get("origin") == "admin_view"
    stamp = now().replace(microsecond=0).isoformat()
    text = re.sub(r"(?m)^version:.*$", f"version: {version}", text)
    if judge_built:
        text = re.sub(r"(?m)^approved_by:.*\n?", "", text).rstrip() + f"\napproved_by: {approval.by}\napproved_on: '{stamp}'\n"
        standing = f"stays draft, approved by {approval.by}, not reviewed by the team"
    else:
        text = re.sub(r"(?m)^status:.*$", "status: published", text)
        text = re.sub(r"(?m)^published_(on|by):.*\n?", "", text).rstrip() + f"\npublished_on: '{stamp}'\npublished_by: {approval.by}\n"
        standing = f"published as version {version}"
    path.write_text(text, encoding="utf-8")

    # The report is written again in full: checkpoint B and the approved documents came after stage 12 wrote it.
    from onboarding.report import build_report

    report_path = ctx.draft_dir / "build_report.json"
    previous = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    report = build_report(ctx)
    report["validation"] = previous.get("validation")
    report["published"] = {"on": stamp, "by": approval.by, "version": version, "standing": standing,
                           "documents_in_search": loaded.get("documents"), "search_app": loaded.get("search_app")}
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return StageResult(
        result=f"{loaded.get('documents', 0)} approved documents in search; the pack {standing}",
        outputs=[report_path],
        facts={"version": version, "standing": standing, "search": {k: loaded.get(k) for k in ("documents", "data_store", "search_app", "seconds")},
               "errors": loaded.get("errors", [])},
    )
