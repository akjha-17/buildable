"""A siting run's code half: create it from a brief, then screen it (the funnel), recording each stage.

The stages are the Pipeline screen's strip: Brief · Find candidates · Rules ·
Measurements · AI review · Your decision. The AI review is the agents' job and
starts after this; screening itself is code and takes well under a second.
"""

import secrets
import time

from app.models import Brief, RunEvent, SitingRun, StageRecord, now
from app.regions import Pack
from app.runs.store import SitingStore
from app.screening.funnel import run_funnel

PLAN = [
    ("brief", "1", "Brief", "agent", "One model call turns your words into a checked brief; code finds the place on the map."),
    ("candidates", "2", "Find candidates", "code", "Every industrial parcel in the region pack that touches your search circle and has the land you need."),
    ("rules", "3", "Rules", "code", "Every hard rule checked for every candidate: protected areas, zones, mangroves, floods, and your grid limit if you set one."),
    ("measurements", "4", "Measurements", "code", "Survivors compared on water today and in 2050, and grid. A site another beats on every measure is dropped; no weighted score."),
    ("review", "5", "AI review", "agent", "Specialist agents and a critic review the top sites for your brief: water supply, policy, community concerns."),
    ("decision", "6", "Your decision", "person", "You decide, separately from the AI's verdict."),
]


def new_run_id() -> str:
    return f"{now():%Y%m%d}-{secrets.token_hex(3)}"


def blank_stages() -> list[StageRecord]:
    return [StageRecord(key=k, number=n, name=name, kind=kind, what=what) for k, n, name, kind, what in PLAN]


def create_run(store: SitingStore, brief: Brief, owner: str, owner_name: str | None, pack: Pack) -> SitingRun:
    run = SitingRun(
        id=new_run_id(),
        owner=owner,
        owner_name=owner_name,
        region=pack.name,
        region_version=pack.config.get("version"),
        brief=brief,
        stages=blank_stages(),
    )
    store.create_run(run)
    return run


def start_run(store: SitingStore, run_id: str, pack: Pack) -> SitingRun:
    """Screen the brief: find candidates, rules, measurements. Writes every site and the funnel counts."""
    run = store.get_run(run_id)
    if run is None:
        raise KeyError(run_id)
    stages = {s.key: s for s in run.stages or blank_stages()}

    def stage(key: str, **fields):
        stages[key] = stages[key].model_copy(update=fields)

    def emit(stage_key: str | None, kind: str, summary: str, level: str = "headline", **detail):
        store.append_event(run_id, RunEvent(stage=stage_key, kind=kind, level=level, summary=summary, detail=detail))

    brief = run.brief
    missing = brief.missing()
    stage("brief", status="done", result=f"{6 - len(missing)} of 6 required fields set" + (f"; missing {', '.join(missing)}" if missing else ""))
    store.update_run(run_id, status="screening", stages=list(stages.values()))
    emit("brief", "stage", f"Brief: {brief.capacity_mw or '?'} MW within {brief.max_distance_km} km of {brief.anchor.name if brief.anchor else '?'}")

    started = time.monotonic()
    result = run_funnel(brief, pack)
    seconds = round(time.monotonic() - started, 2)
    counts, excluded_by = result.counts, result.excluded_by

    stage("candidates", status="done", seconds=seconds, result=f"{counts['candidates']} parcels within {brief.max_distance_km:g} km, {result.params['min_area_ha']:g} ha or more")
    emit("candidates", "stage", stages["candidates"].result, pack=pack.name)
    rule_line = " · ".join(f"{rule} {n}" for rule, n in excluded_by.items() if n)
    stage("rules", status="done", seconds=0, result=f"{counts['passed_rules']} pass · {counts['excluded']} excluded" + (f" ({rule_line})" if rule_line else ""))
    emit("rules", "stage", stages["rules"].result, excluded_by=excluded_by)
    stage("measurements", status="done", seconds=0, result=f"{counts['tradeoff']} in the trade-off set, all to AI review"
          + (f" · {counts['outranked']} ranked lower" if counts.get("outranked") else ""))
    emit("measurements", "stage", stages["measurements"].result, dropped=counts["dropped"], priorities=result.priorities)

    for site in result.sites:
        site.provenance["run_id"] = run_id
        if site.funnel_state == "shortlist":
            site.review = {"status": "queued", "critic_rounds": 0}
    store.put_sites(run_id, result.sites)

    shortlisted = counts["shortlist"]
    if shortlisted:
        stage("review", status="pending", result=f"{shortlisted} sites queued")
    status = "screened" if shortlisted else "no_candidates"
    return store.update_run(
        run_id,
        status=status,
        stages=list(stages.values()),
        funnel={**counts, "excluded_by": excluded_by, "priorities": result.priorities, "params": result.params, "seconds": seconds},
        review_progress={"queued": shortlisted, "running": 0, "done": 0, "failed": 0},
    )
