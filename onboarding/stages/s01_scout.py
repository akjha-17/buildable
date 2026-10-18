"""Stage 1, Scout: an agent finds the jurisdiction's institutions and documents, before checkpoint A.

What it finds goes into the recipe's `scout:` section (so approving the recipe at
checkpoint A covers it), the region's languages, a list of document leads for the
collector (stage 7), and rule proposals a person weighs at checkpoint B.

A recipe that is already approved is never re-scouted: changing it would void the
approval. Maharashtra's recipe was written by hand and approved, so for it this
stage only says so.
"""

import asyncio
import json
from datetime import date

import yaml

from app.agents import MODEL_PRO
from onboarding import geo
from onboarding.agents import scout
from onboarding.agents.session import Usage, run_session
from onboarding.approvals import approval_for
from onboarding.stages.base import StageContext, StageResult

BUDGETS = {"web_search": 16, "fetch_page": 24}
SEEDS_FILE = "sources.scout.yaml"


def fingerprint(ctx: StageContext) -> dict:
    return {"stage": "s01-v1", "region": geo.file_sha256(ctx.pack_dir / "region.yaml"),
            "recipe": geo.file_sha256(ctx.pack_dir / "recipe.yaml")}


def run(ctx: StageContext) -> StageResult:
    approval = approval_for(ctx.pack_dir, "recipe")
    if approval:
        return StageResult(
            result=f"Not needed: the recipe is already approved (by {approval.by}, {approval.on:%d %b %Y})",
            facts={"skipped_because": "the recipe is approved; scouting would change it and void the approval"},
        )
    recipe = yaml.safe_load((ctx.pack_dir / "recipe.yaml").read_text(encoding="utf-8")) or {}
    if recipe.get("scout") and not ctx.options.get("force"):
        done = recipe["scout"]
        return StageResult(result=f"Already scouted on {done.get('on')}: {len(done.get('issuers', []))} institutions, "
                                  f"{len(done.get('leads', 0) or [])} document leads", facts={"scout": done})

    config = ctx.region_config()
    state = {
        "region_label": config.label, "country": config.country,
        "documents_dir": str(ctx.work_dir / "documents"), "budgets": BUDGETS,
    }
    usage = Usage()
    ctx.emit("progress", f"Scout (Gemini Pro) is looking for {config.label}'s institutions and documents: "
             f"up to {BUDGETS['web_search']} searches and {BUDGETS['fetch_page']} pages", level="headline")
    final = asyncio.run(run_session(scout.build(), MODEL_PRO, state, f"Scout {config.label}, {config.country}.", ctx.emit, "Scout", usage))

    issuers = final.get("issuers") or []
    seeds = final.get("seeds") or []
    rules = final.get("rules") or []
    languages = (final.get("languages_found") or {}).get("languages")
    finished = final.get("finished") or {"summary": "The scout stopped without a summary.", "missing": []}
    today = date.today().isoformat()

    # The recipe gains a scout section; region.yaml gains the languages. Both before checkpoint A.
    section = {"on": today, "by": "scout agent (Gemini Pro)", "languages": languages, "issuers": issuers,
               "leads": [{k: s[k] for k in ("title", "issuer", "corpus", "status", "url")} for s in seeds],
               "missing": finished.get("missing", [])}
    text = (ctx.pack_dir / "recipe.yaml").read_text(encoding="utf-8").rstrip() + "\n\n# Found by the scout (stage 1). Approving this recipe approves these too.\n"
    text += yaml.safe_dump({"scout": section}, sort_keys=False, allow_unicode=True, width=110)
    (ctx.pack_dir / "recipe.yaml").write_text(text, encoding="utf-8")
    if languages:
        region = yaml.safe_load((ctx.pack_dir / "region.yaml").read_text(encoding="utf-8"))
        merged = list(dict.fromkeys(["en", *languages])) if "en" not in languages else languages
        region["languages"] = merged
        (ctx.pack_dir / "region.yaml").write_text(yaml.safe_dump(region, sort_keys=False, allow_unicode=True), encoding="utf-8")

    ctx.draft_dir.mkdir(parents=True, exist_ok=True)
    seeds_path = ctx.draft_dir / SEEDS_FILE
    seeds_path.write_text(yaml.safe_dump([{**s, "found_by": "scout agent (stage 1)", "found_on": today, "approved": False} for s in seeds],
                                         sort_keys=False, allow_unicode=True), encoding="utf-8")
    rules_path = ctx.draft_dir / "rule_proposals.yaml"
    rules_path.write_text(yaml.safe_dump(rules, sort_keys=False, allow_unicode=True), encoding="utf-8")
    report = ctx.draft_dir / "scout_report.md"
    lines = [f"# Scout report: {config.label}", "", f"{finished.get('summary', '')}", "", "## Institutions", ""]
    lines += [f"- **{i['kind'].replace('_', ' ')}**: {i['name']} ({i['url']}). {i['why']}" for i in issuers] or ["- none found"]
    lines += ["", "## Document leads", ""] + ([f"- {s['title']} ({s['issuer']}, {s['status']}, {s['corpus']}): {s['url']}" for s in seeds] or ["- none"])
    lines += ["", "## Rule proposals (a person decides at checkpoint B)", ""] + ([f"- {r['rule']}: \"{r['quote']}\" ({r['source_url']})" for r in rules] or ["- none"])
    lines += ["", "## Not found", ""] + ([f"- {m}" for m in finished.get("missing", [])] or ["- nothing reported missing"])
    searches = final.get("searches") or []
    lines += ["", f"Searches: {len(searches)}; pages fetched: {int(final.get('used_fetch_page') or 0)}; cost ${usage.cost:.2f}."]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return StageResult(
        result=f"{len(issuers)} institutions, {len(seeds)} document leads, {len(rules)} rule proposals; "
               f"languages {', '.join(languages or ['not found'])} · {len(searches)} searches, ${usage.cost:.2f}",
        outputs=[seeds_path, rules_path, report],
        facts={"agent": "scout", "model": MODEL_PRO, "searches": searches, "fetches": int(final.get("used_fetch_page") or 0),
               "issuers": len(issuers), "leads": len(seeds), "rule_proposals": len(rules), "missing": finished.get("missing", []),
               "usage": usage.as_dict(), "summary": finished.get("summary")},
    )
