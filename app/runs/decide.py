"""Your decision, the memo, and "why this rank?" (screens §5, D14).

- The decision is the person's, recorded beside the AI verdict and never merged
  with it. Differing from the verdict needs a reason.
- The memo is one Gemini Pro call that may use only the site's approved record;
  code numbers the sources and appends the provenance block, so nothing in the
  memo's footer is the model's.
- "Why this rank?" is computed by code from the same measures and tolerances the
  ranking used; one Flash call only puts the computed facts into words.
"""

import json
import math
import re
from typing import Any

import yaml

from app.models import MeasureSpec, RunEvent, SiteRecord, SitingRun, now
from app.screening.pareto import oriented

VERDICT_WORDS = {"advance": "Advance", "conditional": "Conditional", "do_not_advance": "Do not advance"}


class DecisionRefused(ValueError):
    pass


def record_decision(store, run: SitingRun, site: SiteRecord, decision: str, reason: str | None, by: str, uid: str) -> dict:
    if site.funnel_state != "shortlist":
        raise DecisionRefused("Only shortlisted sites are decided; the others were screened out by code")
    differs = site.verdict is not None and decision != site.verdict
    if differs and not (reason or "").strip():
        raise DecisionRefused("Your decision differs from the AI verdict, so it needs a reason")
    record = {
        "decision": decision,
        "reason": (reason or "").strip() or None,
        "by": by,
        "uid": uid,
        "at": now().isoformat(),
        "ai_verdict": site.verdict,
        "differs_from_ai": differs,
    }
    store.update_site(run.id, site.id, decision=record, memo=None)
    store.append_event(run.id, RunEvent(
        stage="decision", site_id=site.id, agent="You", kind="decision", level="headline",
        summary=f"{site.id}: you decided {VERDICT_WORDS[decision]}"
        + (f" (AI said {VERDICT_WORDS.get(site.verdict, site.verdict)}: {record['reason']})" if differs else ""),
        detail=record,
    ))
    # The run's last stage: how many of the reviewed sites a person has decided.
    sites = [s for s in store.list_sites(run.id) if s.funnel_state == "shortlist"]
    decided = sum(1 for s in sites if (s.decision or (s.id == site.id and record)))
    stages = [st.model_copy(update={"status": "done" if decided == len(sites) else "running",
                                    "result": f"{decided} of {len(sites)} decided"}) if st.key == "decision" else st
              for st in run.stages]
    store.update_run(run.id, stages=stages, status="decided" if decided == len(sites) else run.status)
    return record


# ---- why this rank ----------------------------------------------------------------


def _bucket(value: Any, measure: MeasureSpec) -> float:
    v = oriented(value, measure)
    return math.floor(v / measure.tolerance) if measure.tolerance and math.isfinite(v) else v


def why_rank(a: SiteRecord, b: SiteRecord, measures: list[MeasureSpec], priorities: list[str]) -> dict:
    """Why the higher-ranked of two sites is above the other: the measure that decided, and what would swap them."""
    by_id = {m.id: m for m in measures}
    if b.funnel_state == "excluded" or a.funnel_state == "excluded":
        out = b if b.funnel_state == "excluded" else a
        failed = [c for c in out.exclusions.get("checks", []) if c.get("passed") is False]
        return {"kind": "excluded", "site": out.id, "rules": failed,
                "fact": f"{out.id} was excluded by a hard rule, so it is never ranked: "
                        + "; ".join(f"{c['label']} ({c.get('value')})" for c in failed)}
    dominated = lambda s: s.funnel_state == "dropped" and not s.resilience.get("outranked")
    if dominated(b) or dominated(a):
        out, other = (b, a) if dominated(b) else (a, b)
        beaten_by = out.resilience.get("dominated_by", [])
        return {"kind": "dropped", "site": out.id, "dominated_by": beaten_by,
                "fact": f"{out.id} was dropped at measurements: {', '.join(beaten_by)} "
                        f"{'is' if len(beaten_by) == 1 else 'are'} as good or better on every measure"}
    if a.rank is None or b.rank is None:
        raise DecisionRefused("Both sites need a rank in the trade-off set")
    top, low = (a, b) if a.rank < b.rank else (b, a)
    steps, deciding = [], None
    for name in priorities:
        m = by_id[name]
        vt, vl = top.resilience["metrics"].get(name), low.resilience["metrics"].get(name)
        tied = _bucket(vt, m) == _bucket(vl, m)
        steps.append({"measure": name, "label": m.label, "better": m.better, "tolerance": m.tolerance,
                      top.id: vt, low.id: vl, "tied": tied})
        if not tied:
            deciding = m
            break
    result = {"kind": "ranked", "higher": top.id, "lower": low.id, "ranks": {top.id: top.rank, low.id: low.rank},
              "priorities": priorities, "steps": steps}
    if deciding is None:
        result["fact"] = "They tie on every measure within its tolerance; the larger parcel goes first"
        return result
    vt, vl = top.resilience["metrics"].get(deciding.id), low.resilience["metrics"].get(deciding.id)
    result["deciding_measure"] = deciding.id
    result["gap"] = None if vt is None or vl is None else round(abs(float(vt) - float(vl)), 3)
    # To draw level, the lower site must reach the higher one's tolerance band on this measure.
    if vt is not None:
        t = deciding.tolerance
        if deciding.better == "lower":
            level = (math.floor(float(vt) / t) + 1) * t if t else float(vt)
            result["swap_at"] = {"measure": deciding.id, "needs": "below" if t else "at or below", "value": round(level, 3)}
        else:
            level = -(math.floor(-float(vt) / t) + 1) * t if t else float(vt)
            result["swap_at"] = {"measure": deciding.id, "needs": "above" if t else "at or above", "value": round(level, 3)}
    return result


VERDICT_ORDER = {"advance": 0, "conditional": 1, "do_not_advance": 2}
VERDICT_WORDS = {"advance": "advance", "conditional": "conditional", "do_not_advance": "do not advance"}


def third_person(text: str, who: str = "the adjudicator") -> str:
    """Older records were sometimes written as "I disagree..."; agents speak in the third person."""
    def swap(m: re.Match) -> str:
        before, verb = m.group(1), m.group(3)
        subject = who[0].upper() + who[1:] if before == "" or re.search(r"[.!?]\s+$", before) else who
        irregular = {"am": "is", "are": "is", "have": "has", "do": "does"}
        modal = {"can", "cannot", "could", "will", "would", "should", "may", "might", "must"}
        if verb in modal:
            conj = verb
        elif verb in irregular:
            conj = irregular[verb]
        elif re.search(r"(s|sh|ch|x|z|o)$", verb):
            conj = verb + "es"
        elif re.search(r"[^aeiou]y$", verb):
            conj = verb[:-1] + "ies"
        else:
            conj = verb + "s"
        return f"{before}{subject} {conj}"

    return re.sub(r"(^|[.!?]\s+|\s)(I|We|we)\s+([a-z]+)", swap, text)


def ai_view(a: SiteRecord, b: SiteRecord) -> dict:
    """The AI review's side of the comparison: each verdict with its reasons, and whether it agrees with code's order."""
    sites = {}
    for s in (a, b):
        if s.verdict:
            sites[s.id] = {
                "verdict": s.verdict,
                "confidence": s.confidence,
                "critic_approved": (s.review or {}).get("critic_approved"),
                "code_rank": s.rank,
                "reasons": [re.sub(r"\s*\[[^\]]*\]", "", third_person(r)) for r in s.verdict_reasons][:5],
            }
    if len(sites) < 2 or a.rank is None or b.rank is None:
        return {"sites": sites, "agreement": "not_both_reviewed"}
    top, low = (a, b) if a.rank < b.rank else (b, a)
    vt, vl = VERDICT_ORDER[top.verdict], VERDICT_ORDER[low.verdict]
    agreement = "same_verdict" if vt == vl else "agrees" if vt < vl else "contradicts"
    return {"sites": sites, "agreement": agreement, "better_verdict": None if vt == vl else (top.id if vt < vl else low.id)}


def explain(why: dict) -> str:
    """Plain words, from the computed facts and the AI verdicts only. The AI review's verdicts carry the most weight
    (team's request, 18 Oct); code's ranking follows. Falls back to a sentence built by code."""
    fallback = _plain_ai(why) or why.get("fact") or _plain(why)
    try:
        from google.genai import types

        from app.agents import MODEL_FLASH, client

        prompt = (
            "Explain to a data-centre site-selection lead how these two candidate sites compare, in plain words: at most two "
            "short paragraphs, in the third person (never 'I' or 'we').\n"
            "1. The AI review's verdicts carry the most weight. Start with them: each site's verdict and the main reason for "
            "it, taken from its reasons.\n"
            "2. Then say how code ranked the two on the brief's measured priorities: one measure at a time, differences inside "
            "a tolerance counted as ties, no weighted score.\n"
            "3. If 'agreement' is 'contradicts' (the site code ranked lower has the better verdict), say so plainly and explain, "
            "from the reasons, why the AI review outweighs code's ranking. Code's ranking is not wrong: by design it compares "
            "measured factors only, and the AI review adds what numbers can't show (water-supply documents, policy, community). "
            "Never say code ignored or missed something. If it is 'agrees' or 'same_verdict', say so in one sentence. If a site "
            "has no verdict (not reviewed, excluded or dropped), explain from code's facts only.\n"
            "About 150 words in all. Use only the facts below; add no numbers, sites or reasons, and leave out citations.\n\n"
            f"{json.dumps(why, ensure_ascii=False, default=str)}"
        )
        response = client().models.generate_content(
            model=MODEL_FLASH, contents=prompt,
            config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="low")),
        )
        return (response.text or "").strip() or fallback
    except Exception:  # the computed answer stands on its own
        return fallback


def _plain_ai(why: dict) -> str:
    ai = why.get("ai") or {}
    sites = ai.get("sites") or {}
    if len(sites) < 2:
        return ""
    lines = [f"{sid}: {VERDICT_WORDS[s['verdict']]} ({(s.get('reasons') or ['no reason recorded'])[0]})" for sid, s in sites.items()]
    if ai.get("agreement") == "contradicts":
        lines.append(f"The AI review favours {ai['better_verdict']}, against code's ranking on measured factors alone.")
    elif ai.get("agreement") == "agrees":
        lines.append("The AI review agrees with code's ranking.")
    return " ".join(lines)


def _plain(why: dict) -> str:
    if why.get("kind") != "ranked" or not why.get("deciding_measure"):
        return why.get("fact", "")
    step = why["steps"][-1]
    tied = [s["label"] for s in why["steps"][:-1]]
    swap = why.get("swap_at") or {}
    return (
        (f"They tie on {', '.join(tied)}. " if tied else "")
        + f"{why['higher']} is ahead on {step['label'].lower()} ({step[why['higher']]} against {step[why['lower']]}). "
        + (f"{why['lower']} would draw level with a value {swap['needs']} {swap['value']}." if swap else "")
    )


# ---- the lens summary (screens §4) ----------------------------------------------------

LENSES = {
    "developer": "a data-centre developer's site-selection lead: what stands in the way, what it would cost them to "
                 "commit to, and what is still unknown",
    "regulator": "a state regulator or a community representative: which rules and concerns this site touches, and what "
                 "the developer would have to promise",
}


def lens_summary(site: SiteRecord, lens: str) -> str:
    """Three to five short points from the record's fields only, for one reader. Both lenses read the same evidence (rule 2)."""
    from google.genai import types

    from app.agents import MODEL_FLASH, client

    record = {
        "verdict": site.verdict, "confidence": site.confidence, "reasons": site.verdict_reasons,
        "commitments": site.commitments, "concerns": [{k: c.get(k) for k in ("id", "concern")} for c in site.concerns],
        "open_questions": site.open_questions[:8], "flags": [f.label for f in site.flags],
        "water": site.water, "power": {k: site.power.get(k) for k in ("nearest_ehv_km", "ehv_within_10km")},
    }
    prompt = (f"Summarise this candidate data-centre site for {LENSES[lens]}. Three to five bullet points, each one line of "
              "at most 25 words starting with '- ', plain words, in the third person (never 'I' or 'we'). Use only the "
              "record below; add no facts or numbers; keep the square-bracket citations where you use a reason. Concerns are "
              "things to address, never opposition to avoid.\n\n"
              + json.dumps(record, ensure_ascii=False, default=str))
    response = client().models.generate_content(
        model=MODEL_FLASH, contents=prompt,
        config=types.GenerateContentConfig(temperature=0.2, thinking_config=types.ThinkingConfig(thinking_level="low")),
    )
    return (response.text or "").strip()


# ---- the memo -------------------------------------------------------------------------


def _sources_index(pack_dir) -> dict[str, dict]:
    path = pack_dir / "sources.yaml"
    entries = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else []
    return {e["id"]: e for e in entries or []}


def write_memo(run: SitingRun, site: SiteRecord, pack) -> dict:
    """The siting memo for an Advance or Conditional decision: one Pro call over the approved record only."""
    from google.genai import types

    from app.agents import MODEL_PRO, client

    decision = site.decision or {}
    if decision.get("decision") not in ("advance", "conditional"):
        raise DecisionRefused("A memo is written for Advance and Conditional decisions only")
    sources = _sources_index(pack.config["dir"])
    texts = list(site.verdict_reasons) + [c.get("commitment", "") for c in site.commitments] + list(site.open_questions)
    cited = []
    for text in texts:
        for group in re.findall(r"\[([^\[\]]+)\]", str(text)):
            for piece in group.split(","):
                doc = piece.strip().split("#")[0]
                if doc and doc not in cited and (doc in sources or doc.startswith("live:")):
                    cited.append(doc)
    for item in site.water_supply + site.policy + site.concerns:
        url = item.get("url")
        if url and url not in cited and not any(sources.get(d, {}).get("url") == url for d in cited):
            cited.append(url)
    numbered = []
    for n, ref in enumerate(cited, start=1):
        entry = sources.get(ref)
        if entry:
            numbered.append({"n": n, "ref": ref, "title": entry["title"], "issuer": entry.get("issuer"), "status": entry.get("status"),
                             "date": str(entry.get("date") or ""), "url": entry.get("url")})
        else:
            numbered.append({"n": n, "ref": ref, "title": "Unreviewed item found by the live check" if ref.startswith("live:") else ref,
                             "status": "unreviewed" if ref.startswith("live:") else None, "url": ref if ref.startswith("http") else None})
    record = {
        "site": {k: getattr(site, k) for k in ("id", "name", "district", "area_ha", "distance_km", "rank")},
        "brief": run.brief.model_dump(include={"capacity_mw", "online_year", "cooling", "water_source", "no_potable_water_for_cooling", "anchor", "max_distance_km"}),
        "decision": decision,
        "ai_verdict": {"verdict": site.verdict, "confidence": site.confidence, "reasons": site.verdict_reasons},
        "commitments": site.commitments,
        "concerns": site.concerns,
        "open_questions": site.open_questions,
        "conflicts": site.conflicts,
        "water": site.water, "hazards": site.hazards, "power": site.power, "flags": [f.model_dump() for f in site.flags],
        "hard_rules": site.exclusions.get("checks"),
    }
    prompt = f"""Write a one-page siting memo for an investment committee about one candidate site for a hyperscale data
centre. Use ONLY the record below. Add no fact, number, name or source that is not in it.

Rules:
- A claim from a document cites its source number from the numbered list, e.g. [3]. The record cites documents as
  [doc-id#cN]; replace each with that document's number. A fact computed by code (distances, areas, water stress,
  heat, demand, rule results) cites (code).
- Keep every status: drafts are drafts, announcements are announcements, unreviewed items are unreviewed.
- Community concerns are things the developer will address with the commitments listed; never describe opposition
  as weak or strong.
- This is a screening memo, not a certification: say so in the last line.

Structure, in Markdown:
# {site.id} · {site.name}: {VERDICT_WORDS[decision['decision']]}
One paragraph: the decision, who made it and when, and the AI verdict beside it (and the reason, if they differ).
## Why
## What the developer commits to
(each commitment, and the concern it answers)
## Still to confirm
## The five questions
(one line each: Is it allowed here? Will it stay safe? Will there be water, now and in 2050? Can it get power? What would
it mean for the community around it?)
Do not write a sources section: code adds it.

Numbered sources:
{json.dumps(numbered, ensure_ascii=False)}

The record:
{json.dumps(record, ensure_ascii=False, default=str)}"""
    response = client().models.generate_content(
        model=MODEL_PRO, contents=prompt, config=types.GenerateContentConfig(temperature=0.2),
    )
    body = (response.text or "").strip()
    lines = ["", "## Sources", ""]
    for s in numbered:
        tail = " · ".join(str(x) for x in (s.get("issuer"), s.get("status"), s.get("date")) if x)
        lines.append(f"{s['n']}. {s['title']}" + (f" ({tail})" if tail else "") + (f". {s['url']}" if s.get("url") else ""))
    pack_line = f"{pack.name} pack, version {pack.config.get('version')}, {pack.config.get('status')}"
    lines += [
        "", "## Provenance", "",
        f"- Run {run.id}; site record computed {site.provenance.get('computed_at')}; memo written {now():%Y-%m-%d %H:%M} UTC.",
        f"- {pack_line}. Facts from code: OpenStreetMap, WRI Aqueduct 4.0, Global Flood Database, ESA WorldCover, WDPA, NASA GDDP-CMIP6.",
        f"- AI review: water, policy and community agents, an adjudicator and a critic ({site.review.get('critic_rounds')} rounds, "
        f"{'approved' if site.review.get('critic_approved') else 'not approved'}). Memo: {MODEL_PRO}, from the record above only.",
        "- Screening, not certification: basin-scale water data cannot clear a single parcel.",
    ]
    memo = {"markdown": body + "\n" + "\n".join(lines), "model": MODEL_PRO, "at": now().isoformat(), "sources": numbered}
    return memo
