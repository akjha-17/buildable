"""One site's review, as ADK agents (architecture §5.1).

    site_pipeline   SequentialAgent
    ├── research    ParallelAgent: water, policy, community, each followed by a no-tools formatter
    └── review      LoopAgent, at most 3 rounds:
                    adjudicator -> adjudicator_format -> citation_check (code) -> critic

The order of work is code (the workflow agents); only the judgement steps use a
model. Agents never talk to each other: each writes its result into the
session's state, and the next one reads it.
"""

import json
import os
import re
from collections.abc import AsyncGenerator

from google.adk.agents import BaseAgent, LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.events import Event, EventActions
from google.adk.tools import ToolContext
from google.genai import types

from app.agents import MODEL_FLASH, MODEL_PRO, gemini
from app.agents.schemas import CommunityOut, Draft, PolicyOut, WaterOut
from app.agents.tools.live import news_since_pack
from app.agents.tools.search import search_community_docs, search_policy_docs, search_water_docs
from app.agents.tools.site import heat_days, power, precedents_near, site_facts, water_balance, water_demand, water_stress

MAX_ROUNDS = int(os.environ.get("SITING_MAX_ROUNDS", "3"))
LOW = types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="low"))
MEDIUM = types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="medium"))
TOOL_NAMES = {"site_facts", "water_stress", "water_demand", "water_balance", "power", "precedents_near", "heat_days"}
OPPOSITION = re.compile(r"\b(oppos\w*|protest\w*|resistance|backlash|agitation)\b", re.I)


def citations(texts) -> set[str]:
    """Everything cited in square brackets, read one text at a time."""
    found = set()
    for text in texts:
        for group in re.findall(r"\[([^\[\]]+)\]", str(text)):
            found.update(piece.strip() for piece in group.split(",") if piece.strip())
    return found


def _draft_texts(draft: dict) -> list[str]:
    return (
        list(draft.get("verdict_reasons", []))
        + [c.get("commitment", "") for c in draft.get("commitments", [])]
        + list(draft.get("open_questions", []))
    )

RULES = """Rules you must follow:
- Every number comes from a tool. Never estimate, round up or invent one.
- No source, no claim. A claim from a document ends with its passage_id in square brackets, exactly as the search returned
  it, e.g. [midc-water-rates-2025#c2]. A fact from code (distances, areas, rule results, water stress, demand) ends with
  the tool's name, e.g. [site_facts] or [water_demand].
- When a search returns nothing useful, say "no evidence found" and list it as a gap. A gap is a finding, not a failure.
- Label what each source is: enacted, draft, announced, news or secondary. Never present a draft or a news report as law.
- Items from news_since_pack are unreviewed: say so every time you use one.
- Community concerns are things to address, never a measure of opposition. Never call opposition weak, strong, fierce,
  intense or likely, and never use protests or resistance as a reason for or against a site: state the concern itself
  (e.g. residents' worry about water rationing) and what would answer it.
- This is screening, not certification: never claim a site is cleared, safe or legal.
- Write in the third person. Never write "I", "we", "my" or "our": name your role instead ("the water
  specialist found…", "the adjudicator disagrees…") or leave the subject out."""


def _brief_text(state) -> str:
    brief = state["brief"]
    keep = ["capacity_mw", "online_year", "cooling", "water_source", "no_potable_water_for_cooling", "horizon_year", "max_grid_distance_km"]
    return json.dumps({k: brief.get(k) for k in keep})


def _site_line(state) -> str:
    site = state["site"]
    return f"{site['id']} · {site['name']} · {site['district']} district · {site['area_ha']} ha"


def water_instruction(ctx: ReadonlyContext) -> str:
    s = ctx.state
    return f"""You are the water specialist reviewing one candidate site for a hyperscale data centre.
Site: {_site_line(s)}. Brief: {_brief_text(s)}.

Your question: does documented water supply cover THIS brief's demand, now and through 2050, under its cooling approach and
water source? Where would the water actually come from?

Work like this:
1. Call site_facts, water_stress, heat_days and water_demand (hot days raise evaporative and hybrid cooling's use).
2. Search the water documents (search_water_docs) several ways: the industrial estate's supply terms, recycled or treated
   water, groundwater rules, the district's supply. If the brief rules out potable water for cooling, look for what
   rules it in or out.
3. If passages state volumes, call water_balance with them to compare supply with demand. Code does the sums.
4. Use the 2050 projection, not only today's stress. With closed-loop cooling, note the extra electricity and the water
   used at thermal power plants (water_demand gives it).

{RULES}

Write your findings as plain text: the demand, each possible source with what the documents say (documented, assumed or
missing), the 2050 picture, and the gaps."""


def policy_instruction(ctx: ReadonlyContext) -> str:
    s = ctx.state
    return f"""You are the policy specialist reviewing one candidate site for a hyperscale data centre.
Site: {_site_line(s)}. Brief: {_brief_text(s)}.

Your question: which rules and obligations apply to THIS site? Cover: the clearance route; what each flag on the site
requires (forest land means forest clearance; an eco-sensitive area means the notification's authority); the state's
data-centre and IT policy, and its draft rules (label drafts as drafts); how this brief's load can buy renewable power
(open access); consistency with {s.get('country_name') or 'the country'}'s climate commitments (its NDC); the grid near the site (power tool; capacity
is never known and must be confirmed with the transmission utility).

Work like this:
1. Call site_facts and power.
2. Search the policy documents (search_policy_docs) for each point above.
3. Call news_since_pack once or twice for anything newer than the pack, such as the state's data-centre SOP being notified.

{RULES}

Write your findings as plain text, one obligation per paragraph, each with its source and status."""


def community_instruction(ctx: ReadonlyContext) -> str:
    s = ctx.state
    return f"""You are the community specialist reviewing one candidate site for a hyperscale data centre.
Site: {_site_line(s)}. Brief: {_brief_text(s)}.

Your question: what are people near THIS site concerned about, and where does the evidence conflict? This is concern
mapping, never a prediction of opposition: never say opposition is weak or strong, never rank a site by it.

Work like this:
1. Call site_facts and precedents_near (named projects nearby are context, not findings about this site).
2. Search the community documents (search_community_docs): water, heat, noise, mangroves and floods, transparency.
3. Call news_since_pack once or twice for anything newer than the pack.
4. Where two sources disagree (for example on a project's water use), record both sides as a conflict. Never resolve it.

{RULES}

Write your findings as plain text: each concern with its evidence, then the conflicts, then the gaps."""


def formatter(name: str, findings_key: str, schema, what: str) -> LlmAgent:
    def instruction(ctx: ReadonlyContext) -> str:
        return f"""Turn these findings into the structured list. Copy passage ids and URLs exactly; invent nothing.
Every passage the findings used, with its URL, is listed under "passages".

{what}

Findings:
{ctx.state.get(findings_key, '')}

Passages:
{json.dumps(_passage_index(ctx.state), ensure_ascii=False)[:20000]}"""

    return LlmAgent(
        name=name, model=gemini(MODEL_FLASH), instruction=instruction, output_schema=schema,
        output_key=name.replace("_format", "_out"), include_contents="none", generate_content_config=LOW,
    )


def _passage_index(state) -> list[dict]:
    """Every passage retrieved in this session, without its text: id, title, URL, status."""
    out = []
    for key, value in state.to_dict().items() if hasattr(state, "to_dict") else state.items():
        if key.startswith("passages_"):
            for p in value or []:
                out.append({k: p.get(k) for k in ("passage_id", "title", "url", "status", "reviewed", "published")})
    return out


def _passages_by_id(state) -> dict[str, dict]:
    items = state.to_dict().items() if hasattr(state, "to_dict") else state.items()
    return {p["passage_id"]: p for key, value in items if key.startswith("passages_") for p in value or []}


def adjudicator_instruction(ctx: ReadonlyContext) -> str:
    s = ctx.state
    site = s["site"]
    previous = s.get("draft")
    objections = s.get("code_objections") or []
    critic = [o for o in (s.get("critic_objections") or []) if o.get("round") == s.get("round", 0)]
    revise = ""
    if previous:
        revise = f"""
This is a revision. Your previous draft:
{json.dumps(previous, ensure_ascii=False)}
Objections to answer (fix each one; if evidence is missing, move the point to open_questions):
Code check: {json.dumps(objections, ensure_ascii=False)}
Critic: {json.dumps(critic, ensure_ascii=False)}
"""
    return f"""You are the adjudicator. Decide one candidate site's verdict for this brief, from the specialists' findings.
Site: {_site_line(s)}. Brief: {_brief_text(s)}.
Code's facts: hard rules all passed (it is shortlisted, rank {site.get('rank')} by the brief's priorities); flags:
{json.dumps([f['label'] + ': ' + '; '.join(f.get('detail', [])) for f in site.get('flags', [])], ensure_ascii=False)}

Water findings: {json.dumps(s.get('water_out'), ensure_ascii=False)}
Policy findings: {json.dumps(s.get('policy_out'), ensure_ascii=False)}
Community findings: {json.dumps(s.get('community_out'), ensure_ascii=False)}
{revise}
Verdicts:
- advance: no unresolved obligation that could stop the project, water documented for this demand, concerns answerable.
- conditional: buildable only if specific promises are made and specific things are confirmed.
- do_not_advance: documented water cannot meet this demand, or an obligation makes the site unrealistic for this brief.
Community concerns never decide the verdict: each one becomes a promise (commitment), never a reason against the site.
You may disagree with code's rank; say why, in the third person ("The adjudicator disagrees with code's rank 1
because…"), never "I" or "we".

Write: the verdict; the reasons, each ending with the passage_ids or tool it rests on in square brackets; the promises
(commitments), each answering one concern id from the community findings; the conflicts; your confidence; the open
questions, including grid capacity to confirm with the transmission utility. Be concise: at most 5 reasons of at most
60 words each. {RULES}"""


ADJUDICATOR_FORMAT_WHAT = """Produce the Draft. verdict_reasons keep their square-bracket citations and stay in the third
person: rewrite any "I" or "we" as "the adjudicator". Every commitment's
answers_concern must be a concern id (c1, c2, ...) from the community findings."""


def critic_instruction(ctx: ReadonlyContext) -> str:
    s = ctx.state
    draft = s.get("draft") or {}
    ids = citations(_draft_texts(draft))
    passages = {pid: p for pid, p in _passages_by_id(s).items() if pid in ids}
    site = s["site"]
    items = s.to_dict().items() if hasattr(s, "to_dict") else s.items()
    code_facts = {
        "hard_rules": site["exclusions"]["checks"],
        "nearest_protected_area": site["exclusions"]["protected_area"],
        "flags": [{"label": f["label"], "detail": f.get("detail", [])} for f in site.get("flags", [])],
        "area_ha": site["area_ha"],
        "water": site["water"],
        "power": {k: site["power"].get(k) for k in ("nearest_ehv", "nearest_ehv_km", "ehv_within_10km", "ehv_400kv_within_10km", "grid_capacity")},
        "numbers_tools_returned": {k: v for key, value in items if key.startswith("tool_numbers_") for k, v in (value or {}).items()},
    }
    return f"""You are the critic. Check the adjudicator's draft against the evidence, and object to anything unsupported.
Site: {_site_line(s)}. Brief: {_brief_text(s)}. Round {s.get('round', 1)} of at most {MAX_ROUNDS}.

Draft: {json.dumps(draft, ensure_ascii=False)}
Water findings: {json.dumps(s.get('water_out'), ensure_ascii=False)}
Community concerns: {json.dumps((s.get('community_out') or {}).get('concerns'), ensure_ascii=False)}
The code check already found: {json.dumps(s.get('code_objections') or [], ensure_ascii=False)}
Code's facts (citable as [site_facts], [water_stress], [water_demand], [power]: these are evidence too):
{json.dumps(code_facts, ensure_ascii=False)[:15000]}
The passages the draft cites (with code's facts, the only evidence):
{json.dumps(passages, ensure_ascii=False)[:60000]}

Check:
1. Every claim is supported by the passage it cites (meaning, not just a matching word).
2. No hard rule or flag is ignored.
3. The 2050 water projection is used, not only today's stress.
4. Each promise answers a concern the community specialist actually found.
5. Conflicting evidence is flagged, not silently resolved.
6. Water sources marked documented have a URL; the verdict does not rest on assumed or missing sources without saying so.
7. No verdict reason rests only on unreviewed live items. A concern the live check found may still get a promise and an
   open question, labelled unreviewed.
8. No reason rests on opposition: protests, resistance or how strongly people object are never a reason for or against
   a site. Concerns are things to address with promises.

Object only to MATERIAL problems: a claim with no support or the wrong support, a missed rule or flag, today's stress
used where 2050 matters, a promise answering no concern, a conflict left unflagged, a verdict resting on assumed sources or
unreviewed items, a reason resting on opposition. Do not object to wording, to style, or to points already listed as open questions. Raise at most 3
objections, the most important first, each with raise_objection. If only minor issues remain, approve: approve does not
need a perfect draft, only a supported one.{' This is the last round: approve unless a material problem remains.' if s.get('round', 1) >= MAX_ROUNDS else ''}
Either raise objections or approve, never both."""


def raise_objection(check: str, claim: str, why: str, suggestion: str, tool_context: ToolContext) -> dict:
    """Object to one claim in the draft. The adjudicator must answer it in the next round.

    Args:
        check: which check failed, e.g. "Every claim cites a passage" or "2050 projection used".
        claim: the claim, quoted from the draft.
        why: what is wrong, in one or two sentences, citing the passage if one contradicts it.
        suggestion: how to fix it, e.g. "mark the source as assumed and add the volume to open questions".
    """
    state = tool_context.state
    objection = {"round": state.get("round", 1), "check": check, "claim": claim, "why": why, "suggestion": suggestion}
    state["critic_objections"] = list(state.get("critic_objections") or []) + [objection]
    return {"recorded": True}


def approve(tool_context: ToolContext) -> dict:
    """Approve the draft and end the review. Refused while an objection from this round is open."""
    state = tool_context.state
    this_round = [o for o in (state.get("critic_objections") or []) if o.get("round") == state.get("round", 1)]
    if state.get("code_objections"):
        return {"refused": "The code check found problems in this draft; object to them or let the adjudicator fix them."}
    if this_round:
        return {"refused": "You raised objections this round; the adjudicator must answer them first."}
    state["approved_round"] = state.get("round", 1)
    tool_context.actions.escalate = True  # ends the LoopAgent
    return {"approved": True}


class CitationCheck(BaseAgent):
    """The code check before the critic (D26): structure and provenance, no model.

    Every cited passage must have been retrieved; every documented water source
    must have a URL; every promise must answer a concern that exists; every
    decimal number in the verdict must have come from a tool.
    """

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        objections = check_draft(state)
        round_ = int(state.get("round", 0)) + 1
        summary = "Code check passed" if not objections else f"Code check: {len(objections)} problem(s)"
        yield Event(
            author=self.name,
            invocation_id=ctx.invocation_id,
            content=types.Content(role="model", parts=[types.Part(text=json.dumps({"summary": summary, "objections": objections}))]),
            actions=EventActions(state_delta={"code_objections": objections, "round": round_}),
        )


def check_draft(state) -> list[dict]:
    known = _passages_by_id(state)
    problems = []
    for key, field in (("water_out", "water_supply"), ("policy_out", "policy"), ("community_out", "concerns")):
        for item in (state.get(key) or {}).get(field, []):
            pid = item.get("passage_id")
            if pid and pid not in known:
                problems.append({"check": "Cited passage was retrieved", "claim": item.get("claim") or item.get("concern"), "why": f"passage {pid} was never returned by a search"})
            if key == "water_out" and item.get("status") == "documented" and not item.get("url"):
                problems.append({"check": "Documented water sources have a URL", "claim": item.get("claim"), "why": "marked documented with no URL"})
    draft = state.get("draft") or {}
    concern_ids = {c.get("id") for c in (state.get("community_out") or {}).get("concerns", [])}
    for commitment in draft.get("commitments", []):
        if commitment.get("answers_concern") not in concern_ids:
            problems.append({"check": "Each promise answers a found concern", "claim": commitment.get("commitment"), "why": f"concern {commitment.get('answers_concern')} does not exist"})
    for pid in citations(_draft_texts(draft)):
        if pid in TOOL_NAMES:
            continue
        if ("#" in pid or pid.startswith("live:")) and pid not in known:
            problems.append({"check": "Cited passage was retrieved", "claim": pid, "why": "the verdict cites a passage no search returned"})
    for reason in draft.get("verdict_reasons", []):  # framing rule 1: concerns are addressed, never a reason
        word = OPPOSITION.search(reason.split("[")[0])
        if word:
            problems.append({"check": "No reason rests on opposition", "claim": reason[:160],
                             "why": f"'{word.group(0)}' judges the site by opposition; state the concern and the promise that answers it"})
    numbers = set()
    for key, value in (state.to_dict().items() if hasattr(state, "to_dict") else state.items()):
        if key.startswith("tool_numbers_"):
            numbers.update(float(v) for v in (value or {}).values())
    for reason in draft.get("verdict_reasons", []):
        # A number may also be quoted from a passage the same reason cites ("1 km to 9 km" written as 1.00 and 9.00)
        cited = " ".join(str(known[pid].get("text", "")) for pid in citations([reason]) if pid in known)
        quoted = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", cited.replace(",", ""))}
        for text in re.findall(r"(?<![\w.#])\d+\.\d+(?![\w.])", reason.split("[")[0]):
            value = float(text)
            if numbers and not any(abs(value - n) <= 0.011 or abs(value - n * 100) <= 0.6 for n in numbers | quoted):
                problems.append({"check": "Numbers come from tools", "claim": reason[:160], "why": f"{text} matches no tool's output and no cited passage"})
    return problems


def build_site_pipeline() -> SequentialAgent:
    """A fresh tree per review: an ADK agent can belong to only one parent."""
    specialists = [
        ("water", water_instruction, [site_facts, water_stress, heat_days, water_demand, water_balance, search_water_docs], WaterOut,
         "Fill demand from the water_demand figures quoted in the findings."),
        ("policy", policy_instruction, [site_facts, power, search_policy_docs, news_since_pack], PolicyOut,
         "Items from the live check get status unreviewed and reviewed false."),
        ("community", community_instruction, [site_facts, precedents_near, search_community_docs, news_since_pack], CommunityOut,
         "Number concerns c1, c2, ... Items from the live check get reviewed false."),
    ]
    steps = []
    for name, instruction, tools, schema, what in specialists:
        agent = LlmAgent(name=name, model=gemini(MODEL_FLASH), instruction=instruction, tools=tools, output_key=f"{name}_findings", generate_content_config=LOW)
        steps.append(SequentialAgent(name=f"{name}_step", sub_agents=[agent, formatter(f"{name}_format", f"{name}_findings", schema, what)]))
    research = ParallelAgent(name="research", sub_agents=steps)

    adjudicator = LlmAgent(name="adjudicator", model=gemini(MODEL_FLASH), instruction=adjudicator_instruction, output_key="draft_text", include_contents="none", generate_content_config=MEDIUM)
    adjudicator_format = formatter("adjudicator_format", "draft_text", Draft, ADJUDICATOR_FORMAT_WHAT)
    adjudicator_format.output_key = "draft"
    critic = LlmAgent(
        name="critic", model=gemini(MODEL_PRO), instruction=critic_instruction, tools=[raise_objection, approve],
        include_contents="none", generate_content_config=types.GenerateContentConfig(temperature=0.1),
    )
    review = LoopAgent(name="review", sub_agents=[adjudicator, adjudicator_format, CitationCheck(name="citation_check"), critic], max_iterations=MAX_ROUNDS)
    return SequentialAgent(name="site_pipeline", sub_agents=[research, review])
