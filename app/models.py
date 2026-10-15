"""Contracts shared by the siting app and the onboarding job.

Both systems code against these models, so what a field means is decided in one
place. Two groups live here today:

- the run record: how any long piece of work (a region build now, a siting run
  later) reports what it is doing, as one run document, one document per stage
  and an append-only list of events;
- the first region-pack files: region.yaml and recipe.yaml.

The site record, the brief and the remaining pack files join them as they are
built (CLAUDE.md section 7).
"""

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---- The run record ---------------------------------------------------------

# Who does a stage's work. Shown on screen as CODE / AI / YOU.
StageKind = Literal["code", "agent", "person"]

# not_built: the stage is in the plan but its code does not exist yet.
# waiting:   a checkpoint that needs a person before the run can continue.
StageStatus = Literal["pending", "running", "done", "skipped", "waiting", "failed", "not_built"]

# partial: every stage that exists ran, but some are not built yet.
RunStatus = Literal[
    "running",
    "awaiting_recipe_approval",
    "awaiting_review",
    "awaiting_budget_approval",
    "partial",
    "done",
    "failed",
]

# The siting run's kinds (architecture section 8.2) plus the ones a build needs:
# progress, output, checkpoint, warning.
EventKind = Literal[
    "stage", "progress", "output", "checkpoint", "warning", "error",
    "tool_call", "draft", "consult", "code_check", "objection",
    "live_source", "gap", "approved", "verdict",
]

# headline: worth showing by default. detail: only in the full trace (D17).
EventLevel = Literal["headline", "detail"]


class OutputFile(BaseModel):
    path: str  # relative to the region's draft folder
    sha256: str
    bytes: int


class StageRecord(BaseModel):
    key: str  # "s02", "cpA"
    number: str  # as printed in the docs: "2", "A", "9a"
    name: str
    kind: StageKind
    what: str  # one or two plain sentences: what this stage is for
    status: StageStatus = "pending"
    result: str | None = None  # one line for the stage row
    started_at: datetime | None = None
    finished_at: datetime | None = None
    seconds: float | None = None
    inputs_hash: str | None = None  # what the skip-if-unchanged check compares
    outputs: list[OutputFile] = Field(default_factory=list)
    facts: dict[str, Any] = Field(default_factory=dict)  # counts and provenance
    error: str | None = None


class RunEvent(BaseModel):
    seq: int = 0  # set by the store; the order within one run
    ts: datetime = Field(default_factory=now)
    stage: str | None = None  # region builds
    site_id: str | None = None  # siting runs
    agent: str | None = None
    kind: EventKind
    level: EventLevel = "detail"
    summary: str
    detail: dict[str, Any] = Field(default_factory=dict)


class OnboardingRun(BaseModel):
    id: str
    region: str
    status: RunStatus = "running"
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)  # also the job's heartbeat
    finished_at: datetime | None = None
    args: list[str] = Field(default_factory=list)  # how the job was started
    stage_keys: list[str] = Field(default_factory=list)  # the plan, in order
    waiting_for: str | None = None  # what a person has to do, when stopped


# ---- Region pack files --------------------------------------------------------


class BBox(BaseModel):
    south: float
    west: float
    north: float
    east: float


class Camera(BaseModel):
    lat: float
    lon: float
    zoom: float = 9


class RegionConfig(BaseModel):
    """regions/<name>/region.yaml. Stage 0 checks it; publish fills the rest."""

    model_config = ConfigDict(extra="allow")

    name: str = Field(pattern="^[a-z_]+$")
    label: str
    country: str = Field(min_length=3, max_length=3)  # ISO 3166-1 alpha-3
    status: Literal["draft", "published"] = "draft"
    version: int = 0
    languages: list[str] = Field(min_length=1)
    bbox: BBox
    camera: Camera


class OsmSource(BaseModel):
    adapter: Literal["osm_extract"] = "osm_extract"
    url: str
    fallback_url: str | None = None


class BoundarySource(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source: Literal["osm"] = Field("osm", alias="from")
    relation: int  # OpenStreetMap relation id
    name: str  # cross-check: the relation must carry this name
    admin_level: int = 4
    district_admin_level: int = 5
    # Known answers, checked against what the snapshot gives. Optional.
    expected_area_km2: float | None = None
    expected_districts: int | None = None


class Recipe(BaseModel):
    """regions/<name>/recipe.yaml: which source each stage uses.

    Only the sections a built stage reads are typed; the rest are kept as
    written until their stage exists.
    """

    model_config = ConfigDict(extra="allow")

    osm: OsmSource
    boundary: BoundarySource


class Approval(BaseModel):
    """One entry of regions/<name>/approvals.yaml: a person's sign-off on a file."""

    by: str
    on: datetime
    sha256: str  # of the file as approved; an edit after approval voids it
