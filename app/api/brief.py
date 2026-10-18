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

router = APIRouter(tags=["brief"])
log = logging.getLogger(__name__)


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

    try:
        reading = read_turn(run.brief, history, body.message, call_model=_model())
    except Exception:  # slow or failed: nothing is saved, so the person can simply send it again
        log.exception("brief turn failed for run %s", run.id)
        raise HTTPException(503, "The assistant didn't answer in time. Your brief is unchanged: send the message again.")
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
    missing = brief.missing()
    return {
        "run_id": run.id,
        "brief": brief.model_dump(mode="json"),
        "field_sources": sources,
        "assistant_message": reply,
        "clarify": questions,
        "missing": missing,
        "ready": not missing and brief.region is not None,
        "pin": {"lat": brief.anchor.lat, "lon": brief.anchor.lon} if brief.anchor and brief.anchor.lat is not None else None,
        "region": brief.region,
    }
