"""The AI review: every shortlisted site through the agents, at most 3 at once, in the background (D11).

This is the only place that talks to both ADK and the store (architecture
§5.6). Each site gets its own ADK session, so state such as `water_findings`
never mixes between sites. ADK's events are turned into the run's events (what
the Pipeline screen shows), token counts into the run's cost, and the session's
final state into the site record's findings and verdict.
"""

import asyncio
import json
import time
from datetime import datetime, timezone

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agents import MODEL_FLASH, MODEL_PRO
from app.agents.pipeline import build_site_pipeline
from app.models import RunEvent, SiteRecord
from app.regions import Pack
from app.runs.store import SitingStore

PARALLEL_SITES = 3  # keeps Gemini's requests per minute steady
# USD per million tokens, Vertex AI list prices read from the billing catalogue on 15 Oct 2026.
PRICES = {MODEL_FLASH: (1.50, 7.50), MODEL_PRO: (2.00, 12.00)}
HEADLINE_TOOLS = {"water_demand", "water_balance", "news_since_pack", "raise_objection", "approve"}
LABELS = {"water": "Water", "policy": "Policy", "community": "Community", "adjudicator": "Adjudicator", "critic": "Critic", "citation_check": "Code check"}


class Usage:
    def __init__(self):
        self.calls, self.tokens_in, self.tokens_out, self.cost = 0, 0, 0, 0.0

    def add(self, model: str, metadata) -> None:
        if metadata is None:
            return
        tokens_in = metadata.prompt_token_count or 0
        tokens_out = (metadata.candidates_token_count or 0) + (getattr(metadata, "thoughts_token_count", 0) or 0)
        price_in, price_out = PRICES.get(model, PRICES[MODEL_FLASH])
        self.calls += 1
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.cost += tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out

    def as_dict(self) -> dict:
        return {"model_calls": self.calls, "tokens_in": self.tokens_in, "tokens_out": self.tokens_out, "cost_usd": round(self.cost, 3)}


def to_run_events(site_id: str, event) -> list[RunEvent]:
    """One ADK event becomes zero or more product events, each with a kind and a level (D17)."""
    author = event.author
    agent = LABELS.get(author.removesuffix("_format"), author)
    out = []
    if event.error_message:
        out.append(RunEvent(site_id=site_id, agent=agent, kind="error", level="headline", summary=f"{agent} failed: {event.error_message[:200]}"))
    for part in (event.content.parts if event.content and event.content.parts else []):
        if part.function_call:
            call = part.function_call
            args = dict(call.args or {})
            if call.name == "raise_objection":
                out.append(RunEvent(site_id=site_id, agent=agent, kind="objection", level="headline",
                                    summary=f"Objection: {args.get('check')}: {str(args.get('claim', ''))[:120]}", detail=args))
            elif call.name == "approve":
                pass  # the response says whether it was accepted
            else:
                level = "headline" if call.name in HEADLINE_TOOLS else "detail"
                out.append(RunEvent(site_id=site_id, agent=agent, kind="tool_call", level=level,
                                    summary=f"{call.name}({_short(args)})", detail={"arguments": args}))
        elif part.function_response:
            response = part.function_response
            result = response.response or {}
            if response.name == "approve":
                if result.get("approved"):
                    out.append(RunEvent(site_id=site_id, agent=agent, kind="approved", level="headline", summary="Critic approved the draft"))
                else:
                    out.append(RunEvent(site_id=site_id, agent=agent, kind="warning", level="detail",
                                        summary=f"Approval refused: {result.get('refused', '')[:120]}"))
            elif response.name == "news_since_pack" and result.get("items"):
                out.append(RunEvent(site_id=site_id, agent=agent, kind="live_source", level="headline",
                                    summary=f"Live check: {len(result['items'])} item(s) newer than the pack (unreviewed)", detail=result))
            elif response.name.startswith("search_"):
                n = len(result.get("passages") or [])
                out.append(RunEvent(site_id=site_id, agent=agent, kind="tool_call", level="detail",
                                    summary=f"{response.name} → {n} passage(s)" if n else f"{response.name} → no evidence found",
                                    detail={"result": [{k: p.get(k) for k in ('passage_id', 'title', 'status')} for p in result.get('passages') or []]}))
            elif response.name not in ("raise_objection", "approve"):
                out.append(RunEvent(site_id=site_id, agent=agent, kind="tool_call", level="detail",
                                    summary=f"{response.name} → {_short(result)}", detail={"result": result}))
        elif part.text and author == "citation_check":
            body = json.loads(part.text)
            problems = body["objections"]
            out.append(RunEvent(site_id=site_id, agent=agent, kind="code_check", level="headline" if problems else "detail",
                                summary=body["summary"] + (f": {problems[0]['check']}" if problems else ""), detail=body))
    delta = event.actions.state_delta if event.actions else {}
    if "draft" in delta and isinstance(delta["draft"], dict):
        d = delta["draft"]
        out.append(RunEvent(site_id=site_id, agent="Adjudicator", kind="draft", level="headline",
                            summary=f"Draft: {d.get('verdict', '?').replace('_', ' ')} · {len(d.get('commitments', []))} promise(s) · confidence {d.get('confidence')}", detail=d))
    for key, label in (("water_out", "Water"), ("policy_out", "Policy"), ("community_out", "Community")):
        if key in delta and isinstance(delta[key], dict):
            v = delta[key]
            count = len(v.get("water_supply") or v.get("policy") or v.get("concerns") or [])
            out.append(RunEvent(site_id=site_id, agent=label, kind="stage", level="headline",
                                summary=f"{label} findings: {count} item(s), {len(v.get('gaps') or [])} gap(s)", detail=v))
    return out


def _short(value) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= 90 else text[:87] + "..."


def initial_state(site: SiteRecord, pack: Pack, brief: dict, options: dict) -> dict:
    """What a site's session starts with. Also used by the `adk web` playground (adk_agents/siting)."""
    return {
        "brief": brief,
        "site": site.model_dump(mode="json"),
        "region": pack.name,
        "region_label": pack.config.get("label", pack.name),
        "country_name": pack.config.get("country_name") or pack.config.get("country"),
        "pack_built": str(pack.facts_meta.get("built", ""))[:10] or None,
        "options": options,
        "round": 0,
        "code_objections": [],
        "critic_objections": [],
    }


async def review_site(store: SitingStore, run_id: str, site: SiteRecord, pack: Pack, brief: dict, options: dict, usage: Usage) -> str:
    """Run one site through the agents; write its findings and verdict. Returns the review status."""
    started = time.monotonic()
    await asyncio.to_thread(store.update_site, run_id, site.id, review={"status": "running", "critic_rounds": 0})
    await asyncio.to_thread(store.append_event, run_id, RunEvent(site_id=site.id, agent="AI review", kind="stage", level="headline", summary=f"Review of {site.id} started"))
    runner = Runner(agent=build_site_pipeline(), app_name="siting", session_service=InMemorySessionService())
    session = await runner.session_service.create_session(
        app_name="siting", user_id=run_id, session_id=f"{run_id}-{site.id}",
        state=initial_state(site, pack, brief, options),
    )
    models = {"critic": MODEL_PRO}
    try:
        async for event in runner.run_async(user_id=run_id, session_id=session.id,
                                            new_message=types.Content(role="user", parts=[types.Part(text="Review this site for the brief.")])):
            usage.add(models.get(event.author, MODEL_FLASH), event.usage_metadata)
            for run_event in to_run_events(site.id, event):
                await asyncio.to_thread(store.append_event, run_id, run_event)
    except Exception as error:  # a failed site is recorded and can be retried; it never stops the others
        await asyncio.to_thread(store.update_site, run_id, site.id, review={"status": "failed", "error": f"{type(error).__name__}: {str(error)[:300]}"})
        await asyncio.to_thread(store.append_event, run_id, RunEvent(site_id=site.id, agent="AI review", kind="error", level="headline", summary=f"Review of {site.id} failed: {str(error)[:160]}"))
        return "failed"

    final = (await runner.session_service.get_session(app_name="siting", user_id=run_id, session_id=session.id)).state
    draft = final.get("draft") or {}
    water, policy, community = final.get("water_out") or {}, final.get("policy_out") or {}, final.get("community_out") or {}
    approved = final.get("approved_round") is not None
    rounds = int(final.get("round", 0))
    objections = final.get("critic_objections") or []
    gaps = [f"{label}: {g}" for label, block in (("Water", water), ("Policy", policy), ("Community", community)) for g in block.get("gaps", [])]
    fields = {
        "water_supply": water.get("water_supply", []),
        "water_summary": water.get("summary"),
        "water_demand_text": water.get("demand"),
        "policy": policy.get("policy", []),
        "policy_summary": policy.get("summary"),
        "concerns": community.get("concerns", []),
        "community_summary": community.get("summary"),
        "commitments": draft.get("commitments", []),
        "conflicts": draft.get("conflicts") or community.get("conflicts", []),
        "verdict": draft.get("verdict"),
        "verdict_reasons": draft.get("verdict_reasons", []),
        "confidence": draft.get("confidence"),
        "open_questions": list(dict.fromkeys(draft.get("open_questions", []) + gaps)),
        "review": {
            "status": "done",
            "critic_rounds": rounds,
            "critic_approved": approved,
            "objections": len(objections),
            "open_code_objections": final.get("code_objections") or [],
            "seconds": round(time.monotonic() - started, 1),
            "reviewed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        },
    }
    await asyncio.to_thread(store.update_site, run_id, site.id, **fields)
    await asyncio.to_thread(_record_gaps, pack.name, run_id, site, {"water": water, "policy": policy, "community": community})
    verdict = (draft.get("verdict") or "no verdict").replace("_", " ")
    note = f"critic approved in round {rounds}" if approved else f"critic did not approve after {rounds} rounds"
    await asyncio.to_thread(store.append_event, run_id, RunEvent(site_id=site.id, agent="Verdict", kind="verdict", level="headline",
                                                                 summary=f"{site.id}: {verdict} · {note}", detail={"verdict": draft}))
    return "done"


def _record_gaps(region: str, run_id: str, site: SiteRecord, blocks: dict) -> None:
    """Each "no evidence found" becomes a record the region's next build searches for (agents.md §3.8)."""
    import logging

    from app.docs_store import get_docs
    from app.models import now

    try:
        docs = get_docs()
        for corpus, block in blocks.items():
            for gap in block.get("gaps", []) or []:
                docs.add("region_gaps", {"region": region, "corpus": corpus, "gap": str(gap)[:500], "district": site.district,
                                         "run_id": run_id, "site_id": site.id, "created_at": now().isoformat(), "searched": False})
    except Exception as error:  # a gap not recorded never fails a review
        logging.getLogger(__name__).warning("Recording gaps failed: %s", error)


async def review_run(store: SitingStore, run_id: str, pack: Pack) -> None:
    """Review every shortlisted site of a screened run, then mark the run ready for a decision."""
    run = await asyncio.to_thread(store.get_run, run_id)
    sites = [s for s in await asyncio.to_thread(store.list_sites, run_id) if s.funnel_state == "shortlist"]
    sites.sort(key=lambda s: s.rank or 99)
    stages = {s.key: s for s in run.stages}
    started = time.monotonic()
    stages["review"] = stages["review"].model_copy(update={"status": "running", "started_at": datetime.now(timezone.utc), "result": f"0 of {len(sites)} sites done"})
    await asyncio.to_thread(store.update_run, run_id, status="reviewing", stages=list(stages.values()))
    usage = Usage()
    progress = {"queued": len(sites), "running": 0, "done": 0, "failed": 0}
    lock = asyncio.Lock()
    gate = asyncio.Semaphore(PARALLEL_SITES)

    async def one(site: SiteRecord):
        async with gate:
            async with lock:
                progress["queued"] -= 1
                progress["running"] += 1
                await asyncio.to_thread(store.update_run, run_id, review_progress=dict(progress))
            status = await review_site(store, run_id, site, pack, run.brief.model_dump(), run.options, usage)
            async with lock:
                progress["running"] -= 1
                progress[status] += 1
                stages["review"] = stages["review"].model_copy(update={"result": f"{progress['done']} of {len(sites)} sites done" + (f", {progress['failed']} failed" if progress["failed"] else "")})
                await asyncio.to_thread(store.update_run, run_id, review_progress=dict(progress), usage=usage.as_dict(), stages=list(stages.values()))

    await asyncio.gather(*(one(s) for s in sites))
    stages["review"] = stages["review"].model_copy(update={"status": "done" if not progress["failed"] else "failed", "seconds": round(time.monotonic() - started, 1)})
    stages["decision"] = stages["decision"].model_copy(update={"status": "waiting", "result": f"0 of {progress['done']} decided"})
    await asyncio.to_thread(store.update_run, run_id, status="awaiting_decision", stages=list(stages.values()), usage=usage.as_dict(), review_progress=dict(progress))
    await asyncio.to_thread(store.append_event, run_id, RunEvent(agent="AI review", kind="stage", level="headline",
                                                                 summary=f"AI review finished: {progress['done']} reviewed, {progress['failed']} failed · ${usage.cost:.2f} · {usage.calls} model calls"))
