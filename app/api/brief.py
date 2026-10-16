"""POST /api/brief/turn: one turn of the Brief screen's conversation."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.runs import get_pack, get_store, readable
from app.auth import User, current_user
from app.geocode import geocode
from app.models import Brief
from app.regions import DEFAULT_REGION
from app.runs import service
from app.runs.brief import merge, read_turn
from app.runs.store import SitingStore

router = APIRouter(tags=["brief"])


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

    reading = read_turn(run.brief, history, body.message, call_model=_model())
    brief, sources, code_questions = merge(run.brief, sources, reading, asked, geocode)

    region_note = None
    if brief.anchor and brief.anchor.lat is not None and pack.outline is not None:
        from shapely.geometry import Point

        if pack.outline.contains(Point(brief.anchor.lon, brief.anchor.lat)):
            brief = brief.model_copy(update={"region": pack.name})
            sources["region"] = "fixed"
        else:
            brief = brief.model_copy(update={"region": None})
            region_note = f"{brief.anchor.name} is outside every region pack. You can request this region, or take a quick look with global data."
    questions = code_questions + list(reading.clarify)
    brief = brief.model_copy(update={"clarify": questions})
    reply = reading.reply + (f" {region_note}" if region_note else "") + (" " + " ".join(code_questions) if code_questions else "")
    history = history + [{"role": "user", "text": body.message}, {"role": "assistant", "text": reply}]
    store.update_run(run.id, brief=brief, brief_messages=history, field_sources=sources)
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
