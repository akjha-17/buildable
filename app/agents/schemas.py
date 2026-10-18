"""The structured lists the formatters produce. They use the site record's own field names (docs/project.md §7),
so the orchestrator copies them straight into the record."""

from typing import Literal

from pydantic import BaseModel, Field

SourceStatus = Literal["enacted", "draft", "announced", "news", "secondary", "unreviewed"]


class WaterSupplyItem(BaseModel):
    source: str = Field(description="Where the water would come from, e.g. 'MIDC estate supply' or 'municipal recycled water'")
    status: Literal["documented", "assumed", "missing", "not_used"] = Field(
        description="documented: a retrieved passage says so; assumed: plausible, no passage; missing: looked for, none found; not_used: ruled out by the brief"
    )
    claim: str
    mld: float | None = Field(None, description="Volume, only if the passage states one")
    url: str | None = None
    passage_id: str | None = Field(None, description="The passage_id exactly as the search tool returned it")


class WaterOut(BaseModel):
    summary: str = Field(description="Two or three sentences: does documented supply cover this brief's demand through 2050?")
    demand: str = Field(description="The demand figures from the water_demand tool, quoted")
    water_supply: list[WaterSupplyItem]
    gaps: list[str] = Field(description="Questions the documents could not answer")


class PolicyItem(BaseModel):
    claim: str = Field(description="One obligation or rule that applies to this site, in plain words")
    document: str
    clause: str | None = None
    url: str
    status: SourceStatus
    reviewed: bool = Field(True, description="False only for items from the live check")
    passage_id: str


class PolicyOut(BaseModel):
    summary: str
    policy: list[PolicyItem]
    gaps: list[str]


class Concern(BaseModel):
    id: str = Field(description="c1, c2, ...")
    concern: str = Field(description="What people near here are concerned about, in their terms")
    evidence: str = Field(description="What the passage says, briefly")
    url: str
    passage_id: str
    reviewed: bool = True


class Conflict(BaseModel):
    topic: str
    values: list[str] = Field(description="The differing claims, each with who says it")
    sources: list[str] = Field(description="URLs")


class CommunityOut(BaseModel):
    summary: str
    concerns: list[Concern]
    conflicts: list[Conflict]
    gaps: list[str]


class Commitment(BaseModel):
    commitment: str = Field(description="A concrete promise the developer would make")
    answers_concern: str = Field(description="The id of the concern it answers, e.g. c1")
    cost_note: str | None = None


class Draft(BaseModel):
    verdict: Literal["advance", "conditional", "do_not_advance"]
    verdict_reasons: list[str] = Field(description="Each reason ends with the passage_id(s) or tool it rests on, in square brackets")
    commitments: list[Commitment]
    conflicts: list[Conflict]
    confidence: Literal["low", "medium", "high"]
    open_questions: list[str]
