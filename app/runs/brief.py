"""The brief from the user's words: one Gemini call with structured output per turn (architecture §5.7).

The model fills only what the user said and asks about the rest; it never
guesses and never produces coordinates. Code then finds the place on the map
(geocoding), checks that the place is inside a region pack, applies defaults,
and records where each field came from (user · answered · default · fixed), which
the Brief screen shows as chips.
"""

import json
import os
from typing import Literal

from pydantic import BaseModel, Field

from app.agents import MODEL_FLASH, client
from app.models import Anchor, Brief

# How many sites the AI reviews when the brief doesn't say: SITING_REVIEW_BUDGET (default 5).
DEFAULTS = {"horizon_year": 2050, "heat_threshold_c": 32, "review_budget": int(os.environ.get("SITING_REVIEW_BUDGET", "5"))}
FIELDS = ["anchor", "max_distance_km", "capacity_mw", "online_year", "min_area_ha", "cooling", "water_source",
          "no_potable_water_for_cooling", "max_grid_distance_km", "priorities", "review_budget"]


class BriefReading(BaseModel):
    """What the model may fill: words, numbers and choices. No coordinates."""

    place: str | None = Field(None, description="The place the user named, as they named it, e.g. 'Navi Mumbai'")
    max_distance_km: float | None = Field(None, description="Search radius around the place, in km, only if stated")
    capacity_mw: float | None = Field(None, description="IT load in MW")
    online_year: int | None = None
    min_area_ha: float | None = Field(None, description="Land needed in hectares (1 acre = 0.4047 ha)")
    cooling: Literal["evaporative", "hybrid", "closed_loop", "compare"] | None = None
    water_source: Literal["municipal", "recycled", "compare"] | None = None
    no_potable_water_for_cooling: bool | None = None
    max_grid_distance_km: float | None = Field(None, description="Only if the user states a maximum distance to the grid")
    priorities: list[Literal["water_2050", "water_today", "grid_km", "substations_10km", "flood_events"]] | None = None
    review_budget: int | None = Field(None, description="How many sites the AI should review in depth, only if stated")
    clarify: list[str] = Field(default_factory=list, description="Questions for anything required that is missing or ambiguous")
    reply: str = Field(description="A short reply to the user: what you understood, then your questions")


INSTRUCTION = """You read a data-centre siting brief from a conversation. Fill a field only when the user stated it;
otherwise leave it null and ask. Never guess, never fill a default, never give coordinates.
Required: place, search radius (km), IT load (MW), go-live year, land needed (ha), cooling approach.
"Near X" with no radius is ambiguous: ask "within how many km of X?".
Keep fields already set unless the user changes them. Ask at most two questions at a time, required fields first.
Current brief (fields already set): {current}
Conversation so far: {history}
New message from the user: {message}"""


def read_turn(current: Brief, history: list[dict], message: str, call_model=None) -> BriefReading:
    """One model call. `call_model` replaces Gemini in tests."""
    prompt = INSTRUCTION.format(
        current=json.dumps({k: v for k, v in current.model_dump().items() if v not in (None, [], "") and k != "clarify"}, default=str),
        history=json.dumps(history[-8:], ensure_ascii=False),
        message=message,
    )
    if call_model:
        return call_model(prompt)
    from google.genai import types

    response = client().models.generate_content(
        model=MODEL_FLASH,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=BriefReading,
            thinking_config=types.ThinkingConfig(thinking_level="low"),
        ),
    )
    return BriefReading.model_validate_json(response.text)


def merge(current: Brief, sources: dict, reading: BriefReading, asked: list[str], geocoder) -> tuple[Brief, dict, list[str]]:
    """Fold one turn into the brief. Returns (brief, field sources, extra questions from code)."""
    updates, questions = {}, []
    for field in FIELDS:
        if field == "anchor":
            continue
        value = getattr(reading, field)
        if value is not None and value != getattr(current, field):
            updates[field] = value
            sources[field] = "answered" if asked else "user"
    if reading.place and (current.anchor is None or reading.place.lower() != current.anchor.name.lower()):
        found = geocoder(reading.place)
        if not found:
            questions.append(f"I couldn't find '{reading.place}' on the map. Could you name a nearby town or city?")
        else:
            best = found[0]
            updates["anchor"] = Anchor(name=reading.place, lat=best["lat"], lon=best["lon"])  # code, never the model
            sources["anchor"] = "answered" if asked else "user"
    for field, value in DEFAULTS.items():
        if field not in sources:
            sources[field] = "default"
            updates.setdefault(field, value)
    brief = current.model_copy(update=updates)
    return brief, sources, questions
