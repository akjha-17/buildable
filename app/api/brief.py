"""POST /api/brief/turn: one turn of the Brief screen's conversation."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.runs import get_pack, get_store, readable
from app.auth import User, current_user
from app.geocode import geocode
from app.models import Brief
from app.regions import DEFAULT_REGION, load_region, pack_for_point
from app.runs import service
from app.runs.brief import check, merge, plain, read_turn
from app.runs.store import SitingStore
from app.security.model_armor import Screening, screen_prompt, screen_response

router = APIRouter(tags=["brief"])
log = logging.getLogger(__name__)
WITHHELD = "[withheld: flagged by Model Armor]"


class Turn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    run_id: str | None = None  # None on the first turn: a draft run is created


def _model():
    """Replaced in tests."""
    return None


@router.post("/brief/turn")
def turn(body: Turn, user: User = Depends(current_user), store: SitingStore = Depends(get_store)) -> dict:
    pack = get_pack(DEFAULT_REGION)
    if body.run_id:
        run = readable(store, body.run_id, user)
        if run.status != "draft":
            raise HTTPException(409, "This run has started; its brief can no longer change")
    else:
        run = service.create_run(store, Brief(), user.uid, user.name, pack)
    history = list(run.brief_messages)
    sources = dict(run.field_sources)
    asked = list(run.brief.clarify)

    # Model Armor reads the message before the model does (D49): a flagged message never reaches the model.
    prompt_check = screen_prompt(body.message)
    if prompt_check.blocked:
        return _withheld(store, run, history, body.message, prompt_check, None)
    # The model sees the conversation without withheld turns, so a flagged message can't ride along in a later prompt.
    seen = [{"role": m["role"], "text": m["text"]} for m in history if not m.get("withheld")]
    try:
        reading = read_turn(run.brief, seen, body.message, call_model=_model())
    except Exception:  # slow or failed: nothing is saved, so the person can simply send it again
        log.exception("brief turn failed for run %s", run.id)
        raise HTTPException(503, "The assistant didn't answer in time. Your brief is unchanged: send the message again.")
    # ...and reads the model's reply before the person does: a flagged reply is withheld, its reading discarded.
    response_check = screen_response(reading.reply, prompt=body.message)
    if response_check.blocked:
        return _withheld(store, run, history, body.message, prompt_check, response_check)
    reading, checked = check(run.brief, reading, body.message)
    brief, sources, code_questions = merge(run.brief, sources, reading, asked, geocode)
    code_questions = checked + code_questions

    # The place decides the region: whichever published pack's outline holds it.
    region_note, region_fields = None, {}
    if brief.anchor and brief.anchor.lat is not None:
        found = pack_for_point(brief.anchor.lat, brief.anchor.lon)
        if found:
            brief = brief.model_copy(update={"region": found})
            sources["region"] = "fixed"
            if found != run.region:
                region_fields = {"region": found, "region_version": load_region(found).get("version")}
        else:
            brief = brief.model_copy(update={"region": None})
            region_note = f"{brief.anchor.name} is outside every region pack. You can request this region, or take a quick look with global data."
    questions = code_questions + list(reading.clarify)
    brief = brief.model_copy(update={"clarify": questions})
    if checked:  # the model's reply may confirm a value code just refused: the questions alone, then
        reply = " ".join(questions) + (f" {region_note}" if region_note else "")
    else:
        reply = plain(reading.reply) + (f" {region_note}" if region_note else "") + (" " + " ".join(code_questions) if code_questions else "")
    history = history + [{"role": "user", "text": body.message}, {"role": "assistant", "text": reply}]
    store.update_run(run.id, brief=brief, brief_messages=history, field_sources=sources, **region_fields)
    return _answer(run.id, brief, sources, reply, questions, prompt_check, response_check)


def _answer(run_id: str, brief: Brief, sources: dict, reply: str, questions: list[str],
            prompt_check: Screening, response_check: Screening | None) -> dict:
    missing = brief.missing()
    return {
        "run_id": run_id,
        "brief": brief.model_dump(mode="json"),
        "field_sources": sources,
        "assistant_message": reply,
        "clarify": questions,
        "missing": missing,
        "ready": not missing and brief.region is not None,
        "pin": {"lat": brief.anchor.lat, "lon": brief.anchor.lon} if brief.anchor and brief.anchor.lat is not None else None,
        "region": brief.region,
        "screening": {
            "blocked": prompt_check.blocked or bool(response_check and response_check.blocked),
            "prompt": prompt_check.model_dump(),
            "response": response_check.model_dump() if response_check else None,
        },
    }


def _withheld(store: SitingStore, run, history: list[dict], message: str, prompt_check: Screening, response_check: Screening | None) -> dict:
    """A turn Model Armor flagged: the brief stays as it was, and the turn is logged without the flagged text.

    The person's words are not stored when their message was flagged (it may hold a password or a card number);
    the filters that matched are. Neither entry is shown to the model again.
    """
    flagged = response_check if response_check and response_check.blocked else prompt_check
    what = "couldn't be screened just now" if flagged.error else f"was flagged by Model Armor for {', '.join(flagged.filters)}"
    if flagged is prompt_check:
        reply = (f"This message {what}, so the model never read it and your brief is unchanged. "
                 "I can only help with the siting brief.")
    else:
        reply = f"The assistant's reply {what}, so it was withheld and your brief is unchanged. Could you put it another way?"
    if flagged.error:
        reply += " Please send it again in a moment."
    elif run.brief.clarify:
        reply += f" {run.brief.clarify[0]}"
    log.warning("brief turn withheld for run %s: %s", run.id, flagged.summary())
    entries = [
        {"role": "user", "text": WITHHELD if flagged is prompt_check else message, "withheld": True, "screening": prompt_check.model_dump()},
        {"role": "assistant", "text": reply, "withheld": True, "screening": (response_check or prompt_check).model_dump()},
    ]
    store.update_run(run.id, brief_messages=history + entries)
    return _answer(run.id, run.brief, dict(run.field_sources), reply, list(run.brief.clarify), prompt_check, response_check)
