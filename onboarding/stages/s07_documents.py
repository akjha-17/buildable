"""Stage 7, Documents: the document collector agent, one query-plan cell at a time (docs/agents.md §3.4).

Code builds the plan from the approved recipe: policy topics statewide, water
statewide and in the districts with the most industrial land, community concerns
in those districts, in each of the region's languages; plus a cell for each
recent gap the run-time agents reported (§3.8). Each cell is a short Gemini
Flash session with its own budget, four at a time.

What comes out is a draft, never used until a person approves it at checkpoint B:
  sources.draft.yaml       every document saved, with who found it, the search,
                           its hash and the support check's verdict on its labels
  precedents.draft.csv     named company projects, placed on the map by code
  collector_report.md      the coverage matrix (corpus x place x language) and the gaps
"""

import asyncio
import csv
import json
import re
from datetime import date

import yaml

from app.agents import MODEL_FLASH
from onboarding import geo
from onboarding.adapters import nominatim
from onboarding.agents import collector
from onboarding.agents.session import Usage, run_session
from onboarding.stages.base import StageContext, StageResult

CELL_BUDGET = {"web_search": 3, "fetch_page": 5, "save_draft_document": 3}
PARALLEL = 4
TOP_DISTRICTS = 3
LANGUAGE_NAMES = {"en": "English", "mr": "Marathi", "hi": "Hindi", "ms": "Malay", "ta": "Tamil", "te": "Telugu", "kn": "Kannada",
                  "gu": "Gujarati", "bn": "Bengali", "th": "Thai", "id": "Indonesian", "vi": "Vietnamese", "ja": "Japanese",
                  "ko": "Korean", "zh": "Chinese", "tl": "Filipino", "ur": "Urdu", "ml": "Malayalam", "pa": "Punjabi", "or": "Odia"}
POLICY_TOPICS = [
    ("data-centre or IT policy, and any data-centre standard operating procedure", "it_or_data_centre_policy"),
    ("open access to renewable power, and the regulator's orders for large loads", "electricity_regulator"),
    ("the state transmission plan and new high-voltage substations", "transmission_utility"),
    ("environmental clearance for industrial and building projects; eco-sensitive zone notifications", "clearance_body"),
]
DRAFTS = "sources.draft.yaml"
PRECEDENTS = "precedents.draft.csv"


def fingerprint(ctx: StageContext) -> dict:
    return {"stage": "s07-v1", "recipe": geo.file_sha256(ctx.pack_dir / "recipe.yaml"),
            "sources": geo.file_sha256(ctx.pack_dir / "sources.yaml"),
            "districts": geo.file_sha256(ctx.draft_dir / "districts.geojson"), "gaps": len(_open_gaps(ctx))}


def _district(name: str) -> str:
    return re.sub(r"\s+district$", "", name or "", flags=re.I).strip()


def _open_gaps(ctx: StageContext) -> list[dict]:
    try:
        from app.docs_store import get_docs

        return [g for g in get_docs().list("region_gaps", {"region": ctx.region}, limit=50) if not g.get("searched")]
    except Exception:
        return []


def _ranked_districts(ctx: StageContext) -> list[str]:
    """Districts with the most industrial land first: from the parcels if built, else from the snapshot."""
    from shapely.geometry import shape

    districts_path = ctx.draft_dir / "districts.geojson"
    if not districts_path.exists():
        return []
    areas = [(_district(f["properties"]["name"]), shape(f["geometry"])) for f in json.loads(districts_path.read_text(encoding="utf-8"))["features"]]
    counts = {name: 0 for name, _ in areas}
    parcels = ctx.draft_dir / "parcels.geojson"
    if parcels.exists():
        for f in json.loads(parcels.read_text(encoding="utf-8"))["features"]:
            d = _district(f["properties"].get("district") or "")
            if d in counts:
                counts[d] += 1
    else:
        from onboarding.adapters import osm_extract

        snapshot = osm_extract.load_snapshot(ctx.work_dir / "osm")
        source = ctx.recipe().section("parcels")
        path = osm_extract.tagged_extract(snapshot, ctx.work_dir / "osm", "industrial", source.tags)
        from shapely.strtree import STRtree

        tree = STRtree([a for _, a in areas])
        for f in osm_extract.tagged_features(path, source.tags, set()):
            point = f.geometry.representative_point()
            for i in tree.query(point, predicate="intersects"):
                counts[areas[int(i)][0]] += 1
    return [d for d, n in sorted(counts.items(), key=lambda kv: -kv[1]) if n > 0]


def query_plan(ctx: StageContext) -> list[dict]:
    """Code's plan: which corpus, where, in which language. Each cell becomes one short agent session."""
    recipe = yaml.safe_load((ctx.pack_dir / "recipe.yaml").read_text(encoding="utf-8")) or {}
    config = ctx.region_config()
    languages = list(dict.fromkeys(config.languages))
    local = [l for l in languages if l != "en"]
    issuers = (recipe.get("scout") or {}).get("issuers") or []
    names = lambda kinds: [i["name"] for i in issuers if i["kind"] in kinds][:3]
    districts = _ranked_districts(ctx)[:TOP_DISTRICTS]
    cells = []
    for focus, kind in POLICY_TOPICS:
        cells.append({"corpus": "policy", "scope": f"{config.label} (statewide)", "language": "en", "focus": focus, "hints": names({kind})})
    cells.append({"corpus": "water", "scope": f"{config.label} (statewide)", "language": "en",
                  "hints": names({"water_policy", "bulk_water_supplier", "groundwater_authority", "industrial_development_agency"})})
    for d in districts:
        for lang in ["en", *local[:1]]:
            cells.append({"corpus": "water", "scope": f"{d} district", "language": lang, "district": d,
                          "hints": names({"bulk_water_supplier", "industrial_development_agency"})})
            cells.append({"corpus": "community", "scope": f"{d} district", "language": lang, "district": d,
                          "hints": names({"local_news", "clearance_body", "pollution_control_board"})})
    for gap in _open_gaps(ctx)[:2]:
        cells.append({"corpus": gap.get("corpus", "policy"), "scope": f"{gap.get('district') or config.label}", "language": "en",
                      "focus": f"a gap a siting run reported: {gap['gap'][:200]}", "hints": [], "gap_id": gap.get("id"),
                      "district": gap.get("district")})
    for n, cell in enumerate(cells, start=1):
        cell["id"] = f"c{n:02d}"
        cell["language_name"] = LANGUAGE_NAMES.get(cell["language"], cell["language"])
    return cells


def run(ctx: StageContext) -> StageResult:
    config = ctx.region_config()
    cells = query_plan(ctx)
    existing = yaml.safe_load((ctx.pack_dir / "sources.yaml").read_text(encoding="utf-8")) if (ctx.pack_dir / "sources.yaml").exists() else []
    existing = existing or []
    seeds_path = ctx.draft_dir / "sources.scout.yaml"
    seeds = (yaml.safe_load(seeds_path.read_text(encoding="utf-8")) or []) if seeds_path.exists() else []
    districts_path = ctx.draft_dir / "districts.geojson"
    district_names = [_district(f["properties"]["name"]) for f in json.loads(districts_path.read_text(encoding="utf-8"))["features"]] if districts_path.exists() else []
    already = [f"{e['title']} ({e.get('url')})" for e in existing] + [f"{s['title']} ({s['url']})" for s in seeds]
    ctx.emit("progress", f"Query plan: {len(cells)} cells (policy, water and community; "
             f"{', '.join(sorted({c['language_name'] for c in cells}))}); {PARALLEL} at a time, each up to "
             f"{CELL_BUDGET['web_search']} searches and {CELL_BUDGET['fetch_page']} pages", level="headline",
             plan=[{k: c.get(k) for k in ("id", "corpus", "scope", "language", "hints", "focus")} for c in cells])

    usage = Usage()

    async def one(cell, gate):
        async with gate:
            state = {"cell": cell, "region_label": config.label, "districts": district_names, "already": already,
                     "documents_dir": str(ctx.work_dir / "documents"), "budgets": CELL_BUDGET}
            label = f"Collector {cell['id']}"
            try:
                final = await run_session(collector.build(), MODEL_FLASH, state,
                                          f"Collect {cell['corpus']} documents for {cell['scope']} in {cell['language_name']}.",
                                          ctx.emit, label, usage)
            except Exception as error:
                ctx.emit("warning", f"{label} failed: {type(error).__name__}: {str(error)[:160]}", level="headline")
                final = {"finished": {"found": 0, "gaps": [f"the cell failed: {type(error).__name__}"]}}
            done = final.get("finished") or {"found": len(final.get("saved") or []), "gaps": []}
            ctx.emit("progress", f"{label} ({cell['corpus']}, {cell['scope']}, {cell['language_name']}): "
                     f"{len(final.get('saved') or [])} saved" + (f"; gaps: {'; '.join(done.get('gaps', []))[:160]}" if done.get("gaps") else ""),
                     level="headline")
            return cell, final

    async def all_cells():
        gate = asyncio.Semaphore(PARALLEL)
        return await asyncio.gather(*(one(c, gate) for c in cells))

    results = asyncio.run(all_cells())

    # Code keeps one entry per document: same hash or same address is the same document.
    known = {e.get("sha256") for e in existing if e.get("sha256")} | {e.get("url") for e in existing}
    drafts, precedents, matrix, gaps = [], [], [], []
    today = date.today().isoformat()
    for seed in seeds:
        if seed["sha256"] in known or seed["url"] in known:
            continue
        known |= {seed["sha256"], seed["url"]}
        drafts.append({**_entry(seed, config, today, "scout agent (stage 1)", "scout"), "corpus": seed["corpus"]})
    for cell, final in results:
        saved = final.get("saved") or []
        kept = 0
        for s in saved:
            if s["sha256"] in known or s["url"] in known:
                continue
            known |= {s["sha256"], s["url"]}
            drafts.append(_entry(s, config, today, "document collector agent (stage 7)", cell["id"]))
            kept += 1
        precedents += final.get("precedents") or []
        finished = final.get("finished") or {}
        matrix.append({"cell": cell["id"], "corpus": cell["corpus"], "scope": cell["scope"], "language": cell["language"],
                       "searches": len(final.get("searches") or []), "fetched": int(final.get("used_fetch_page") or 0),
                       "saved": len(saved), "kept": kept, "gaps": finished.get("gaps", [])})
        gaps += [{"cell": cell["id"], "gap": g} for g in finished.get("gaps", [])]

    # The source-support check: one Flash call per draft, against the document's own text.
    for d in drafts:
        text_path = ctx.work_dir / "documents" / f"{d['sha256'][:16]}.txt"
        d["support"] = collector.support_check(d, text_path.read_text(encoding="utf-8")) if text_path.exists() else {"error": "no text"}
        d["support_flags"] = [k for k, v in d["support"].items() if isinstance(v, dict) and v.get("verdict") == "contradicted"]
    ctx.emit("progress", f"Source-support check on {len(drafts)} drafts: "
             f"{sum(1 for d in drafts if d['support_flags'])} with a label the text contradicts", level="headline")

    ctx.draft_dir.mkdir(parents=True, exist_ok=True)
    drafts_path = ctx.draft_dir / DRAFTS
    drafts_path.write_text("# Draft documents: none is used until a person approves it at checkpoint B.\n"
                           + yaml.safe_dump(drafts, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")
    precedents_path = _write_precedents(ctx, precedents, config, today)
    report = _report(ctx, config, drafts, matrix, gaps, precedents, usage)
    for cell in cells:
        if cell.get("gap_id"):
            try:
                from app.docs_store import get_docs

                get_docs().update("region_gaps", cell["gap_id"], {"searched": True, "searched_on": today})
            except Exception:
                pass
    searches = sum(m["searches"] for m in matrix)
    return StageResult(
        result=f"{len(drafts)} draft documents from {len(cells)} cells ({searches} searches), {len(precedents)} named projects, "
               f"{len(gaps)} gaps · ${usage.cost:.2f}. A person approves them at checkpoint B",
        outputs=[drafts_path, precedents_path, report],
        facts={"agent": "document collector", "model": MODEL_FLASH, "cells": len(cells), "searches": searches,
               "fetches": sum(m["fetched"] for m in matrix), "drafts": len(drafts), "precedents": len(precedents),
               "gaps": len(gaps), "coverage": matrix, "usage": usage.as_dict(),
               "by_corpus": {c: sum(1 for d in drafts if d["corpus"] == c) for c in ("policy", "water", "community")}},
    )


def _entry(found: dict, config, today: str, by: str, cell: str) -> dict:
    slug = re.sub(r"[^a-z0-9]+", "-", f"{found.get('issuer', '')[:20]} {found.get('title', '')[:40]}".lower()).strip("-")[:60]
    return {
        "id": f"{slug or 'doc'}-{found['sha256'][:6]}",
        "title": found.get("title"), "issuer": found.get("issuer"), "date": found.get("date") or "unknown",
        "corpus": found.get("corpus"), "status": found.get("status"),
        "district": ", ".join(found.get("districts") or ["statewide"]) if found.get("districts") else "statewide",
        "language": found.get("language") or "en", "url": found["url"],
        "found_query": found.get("found_query"), "found_by": by, "found_on": today, "cell": cell,
        "why": found.get("why"), "retrieved": found.get("retrieved"), "sha256": found["sha256"], "bytes": found.get("bytes"),
        "mime_type": found.get("content_type"), "file": found.get("file"),
        "licence": "not ours to republish: URL and hash only", "approved": False,
    }


def _write_precedents(ctx: StageContext, precedents: list[dict], config, today: str):
    path = ctx.draft_dir / PRECEDENTS
    country = None
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "company", "lat", "lon", "precision", "geocoded_as", "geocoded_by", "source_id", "source_url", "recorded"])
        seen = set()
        for p in precedents:
            key = (p["company"].lower(), p["place_name"].lower())
            if key in seen:
                continue
            seen.add(key)
            try:
                found = nominatim.place(f"{p['place_name']}, {config.label}", country, cache_dir=ctx.work_dir / "cache")
            except Exception:
                found = None
            if not found:
                continue  # a place code can't find is not placed: a model never gives coordinates
            writer.writerow([f"{p['company']} {p['project']}, {p['place_name']}", p["company"], round(found["lat"], 6), round(found["lon"], 6),
                             found["precision"], found["display_name"][:120], "OpenStreetMap Nominatim", "collector", p["url"], today])
    return path


def _report(ctx, config, drafts, matrix, gaps, precedents, usage):
    path = ctx.draft_dir / "collector_report.md"
    lines = [f"# Document collector: {config.label}", "",
             f"{len(drafts)} draft documents, {len(precedents)} named projects, {len(gaps)} gaps. Cost ${usage.cost:.2f}.", "",
             "## Coverage (corpus x place x language)", "", "| Cell | Corpus | Where | Language | Searches | Pages | Saved | Kept | Gaps |",
             "|---|---|---|---|---|---|---|---|---|"]
    lines += [f"| {m['cell']} | {m['corpus']} | {m['scope']} | {m['language']} | {m['searches']} | {m['fetched']} | {m['saved']} | {m['kept']} | "
              f"{'; '.join(m['gaps'])[:120]} |" for m in matrix]
    lines += ["", "## Drafts", ""]
    lines += [f"- **{d['title']}** ({d['issuer']}, {d['status']}, {d['corpus']}, {d['district']}){' ⚠ ' + ', '.join(d['support_flags']) + ' contradicted' if d['support_flags'] else ''}: {d['url']}"
              for d in drafts] or ["- none"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
