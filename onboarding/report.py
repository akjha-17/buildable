"""build_report.json: how a region pack was built, for the app's "How this region was built" drawer (D24).

Everything here is read from the build's own records and files: which data and
when, counts, what each stage did and who did it (code, agent, person), what the
two agents did and cost, what Earth Engine computed, the checkpoints, the gaps.
"""

import json
from pathlib import Path

import yaml

from app.models import now
from onboarding.approvals import approval_for

KINDS = {"code": "CODE", "agent": "AGENT", "person": "PERSON"}


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _read_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None


def build_report(ctx) -> dict:
    records: dict = ctx.options.get("records") or {}
    # A build that started part-way has no facts for the earlier stages; the build state keeps each stage's latest.
    state = _read_json(ctx.work_dir / "state.json")
    facts = lambda key: (records.get(key) or {}).get("facts") or (state.get(key) or {}).get("facts") or {}
    config = ctx.region_config()
    draft, pack = ctx.draft_dir, ctx.pack_dir
    meta = _read_json(draft / "parcel_facts.json").get("meta", {})
    layers = _read_json(draft / "layers" / "index.json")
    drafts = _read_yaml(draft / "sources.draft.yaml") or []
    sources = _read_yaml(pack / "sources.yaml") or []
    snapshot = facts("s02").get("snapshot") or {}

    # Earth Engine's work, one row per question asked (D38).
    earth_engine = [{"stage": "9a", "name": name, **row} for name, row in (facts("s09a").get("earth_engine") or {}).items()]
    if facts("s10").get("earth_engine"):
        earth_engine.append({"stage": "10", "name": "map layer cells", **facts("s10")["earth_engine"]})
    if facts("s03").get("earth_engine"):
        earth_engine.append({"stage": "3", "name": "coverage check", **facts("s03")["earth_engine"]})

    agents = {}
    for key, name in (("s01", "scout"), ("s07", "document_collector")):
        f = facts(key)
        if f:
            agents[name] = {k: f.get(k) for k in ("model", "searches", "fetches", "issuers", "leads", "rule_proposals", "cells",
                                                    "drafts", "precedents", "gaps", "usage", "summary", "missing", "by_corpus",
                                                    "skipped_because")
                            if f.get(k) is not None}
            if isinstance(agents[name].get("searches"), list):
                agents[name]["searches"] = len(agents[name]["searches"])

    checkpoints = {}
    for what, label in (("recipe", "A"), ("pack", "B")):
        approval = approval_for(pack, what)
        checkpoints[label] = approval.model_dump(mode="json") if approval else None

    gaps = []
    try:
        from app.docs_store import get_docs

        gaps = [{k: g.get(k) for k in ("corpus", "district", "gap", "searched")} for g in get_docs().list("region_gaps", {"region": ctx.region}, limit=20)]
    except Exception:
        pass

    return {
        "region": {"name": config.name, "label": config.label, "country": config.country, "status": config.status,
                   "version": config.version, "origin": getattr(config, "origin", None) or "git"},
        "run_id": ctx.options.get("run_id"),
        "written": now().replace(microsecond=0).isoformat(),
        "data": {
            "openstreetmap": {"snapshot": snapshot.get("file"), "data_until": snapshot.get("data_until"), "licence": "© OpenStreetMap contributors, ODbL"},
            "facts_built": meta.get("built"),
            "datasets": meta.get("provenance", {}),
            "coverage": facts("s03").get("coverage"),
        },
        "counts": {
            "districts": (facts("s02").get("districts") or {}).get("count"),
            "protected_areas": (facts("s04").get("counts") or {}).get("inside_outline"),
            "eco_sensitive_zones": (facts("s05").get("zones") or {}).get("count"),
            "parcels": len(_read_json(draft / "parcel_facts.json").get("parcels", {})),
            "substations": (facts("s06").get("counts") or {}).get("ehv_inside_outline"),
            "documents_proposed": len(drafts),
            "documents_approved": sum(1 for s in sources if s.get("approved")),
            "layers": len(layers.get("layers", [])),
            "hexagons": layers.get("cells"),
        },
        "stages": [
            {"key": r.get("key"), "number": r.get("number"), "name": r.get("name"), "kind": KINDS.get(r.get("kind"), r.get("kind")),
             "status": r.get("status"), "result": r.get("result"), "seconds": r.get("seconds")}
            for r in records.values()  # the runner keeps them in plan order
        ],
        "agents": agents,
        "earth_engine": earth_engine,
        "checkpoints": checkpoints,
        "coverage_matrix": facts("s07").get("coverage") or [],
        "gaps": gaps,
        "note": "Screening, not certification. Shapes from OpenStreetMap as mapped.",
    }
