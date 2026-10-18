"""Contracts shared by the siting app and the onboarding job.

Both systems code against these models, so what a field means is decided in one
place. Two groups live here today:

- the run record: how any long piece of work (a region build now, a siting run
  later) reports what it is doing, as one run document, one document per stage
  and an append-only list of events;
- the first region-pack files: region.yaml and recipe.yaml.

The site record, the brief and the remaining pack files join them as they are
built (docs/project.md section 7).
"""

import os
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
StageStatus = Literal["pending", "running", "done", "skipped", "waiting", "failed", "not_built", "stopped"]

# partial: every stage that exists ran, but some are not built yet.
RunStatus = Literal[
    "queued",  # the API asked Cloud Run to start the job; its container is not up yet
    "running",
    "awaiting_recipe_approval",
    "awaiting_review",
    "awaiting_budget_approval",
    "partial",
    "done",
    "failed",
    "stopped",  # a person stopped it; it can be continued
]

# The siting run's kinds (architecture section 8.2) plus the ones a build needs:
# progress, output, checkpoint, warning.
EventKind = Literal[
    "stage", "progress", "output", "checkpoint", "warning", "error",
    "tool_call", "draft", "consult", "code_check", "objection",
    "live_source", "gap", "approved", "verdict", "decision",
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
    started_by: str | None = None  # the signed-in user's uid: the per-user daily limit counts it (D36, D42)
    started_by_name: str | None = None
    where: str = "this machine"  # "this machine" or "Cloud Run Job"
    execution: str | None = None  # the Cloud Run Job execution running it, when there is one
    stop_requested: bool = False  # a person pressed Stop; the job's heartbeat ends it within seconds
    stopped_by: str | None = None
    version: int | None = None  # the pack version this build published, if it did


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
    country: str = Field(min_length=2, max_length=3)  # ISO 3166-1: alpha-3 (Maharashtra), alpha-2 for a region defined from a place name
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
    district_admin_level: int | None = 5  # None: stage 2 finds the level that splits the region
    # Known answers, checked against what the snapshot gives. Optional.
    expected_area_km2: float | None = None
    expected_districts: int | None = None


def _tags(values: list[str]) -> list[tuple[str, str]]:
    """["landuse=industrial"] -> [("landuse", "industrial")], the form the OpenStreetMap reader takes."""
    pairs = []
    for value in values:
        key, sep, tag_value = value.partition("=")
        if not sep or not key or not tag_value:
            raise ValueError(f"'{value}' is not a key=value tag")
        pairs.append((key.strip(), tag_value.strip()))
    return pairs


class ProtectedAreasSource(BaseModel):
    """Stages 4 and 5: parks, sanctuaries and zones from the snapshot; international designations from WDPA."""

    osm_tags: list[str] = ["boundary=protected_area", "boundary=national_park", "leisure=nature_reserve"]
    wdpa_designations: list[str] = []  # WDPA DESIG_ENG values that count as protected areas (rule R1)
    margin_km: float = 25  # also keep areas just across the border, for distances

    @property
    def tags(self) -> list[tuple[str, str]]:
        return _tags(self.osm_tags)


class SubstationsSource(BaseModel):
    """Stage 6: existing substations from the snapshot."""

    min_voltage_kv: float = 220
    margin_km: float = 25  # a parcel near the border may be fed from the next state


class ParcelsSource(BaseModel):
    """Stage 8: industrial land from the snapshot."""

    osm_tags: list[str] = ["landuse=industrial"]
    min_area_ha: float = 5  # smaller merged plots are slivers, not data-centre sites

    @property
    def tags(self) -> list[tuple[str, str]]:
        return _tags(self.osm_tags)


class EarthEngineSource(BaseModel):
    """Stage 9a: the Earth Engine datasets read for every parcel."""

    water_baseline: str = "WRI/Aqueduct_Water_Risk/V4/baseline_annual"
    water_future: str = "WRI/Aqueduct_Water_Risk/V4/future_annual"
    water_2050_column: str = "bau50_ws_x_r"  # business as usual, 2050, water stress, raw ratio
    floods: str = "GLOBAL_FLOOD_DB/MODIS_EVENTS/V1"
    land_cover: str = "ESA/WorldCover/v200"
    mangrove_class: int = 95
    tree_class: int = 10
    mangrove_buffer_m: float = 50  # rule R3
    wdpa: str = "WCMC/WDPA/current/polygons"
    chunk: int = 200  # parcels per request
    # Heat (D10, open question #19): days above, and degree-days above, each threshold.
    # Earth Engine's CMIP6 copy has no ssp370 (checked 17 Oct 2026); ssp245 and ssp585 are kept.
    heat: str = "NASA/GDDP-CMIP6"
    # Each has daily maximum temperature (tasmax) in all three periods; IITM-ESM has none in Earth Engine.
    heat_models: list[str] = ["ACCESS-CM2", "EC-Earth3", "GFDL-ESM4", "MIROC6", "MPI-ESM1-2-HR", "MRI-ESM2-0"]
    heat_scenarios: list[str] = ["ssp245", "ssp585"]
    heat_thresholds_c: list[float] = [27, 29.4, 32]
    heat_baseline_years: tuple[int, int] = (1995, 2014)  # modelled "today"
    heat_2050_years: tuple[int, int] = (2045, 2055)


class LayersSource(BaseModel):
    """Stage 10: the hexagon layers drawn on the map."""

    h3_resolution: int = 6  # cells of about 36 km²
    scale_m: float = 100  # Earth Engine's pixel size for the layer questions: map grade, not rule grade
    chunk: int = 400  # cells per request


class Recipe(BaseModel):
    """regions/<name>/recipe.yaml: which source each stage uses.

    Only the sections a built stage reads are typed; the rest are kept as
    written until their stage exists.
    """

    model_config = ConfigDict(extra="allow")

    osm: OsmSource
    boundary: BoundarySource
    protected_areas: ProtectedAreasSource | None = None
    substations: SubstationsSource | None = None
    parcels: ParcelsSource | None = None
    earth_engine: EarthEngineSource | None = None
    layers: LayersSource = Field(default_factory=LayersSource)

    def section(self, name: str):
        """A typed section a stage needs, or a clear error saying the recipe lacks it."""
        value = getattr(self, name)
        if value is None:
            raise ValueError(f"The recipe has no `{name}` section, which this stage reads")
        return value


class Approval(BaseModel):
    """One entry of regions/<name>/approvals.yaml: a person's sign-off on a file."""

    by: str
    on: datetime
    sha256: str  # of the file as approved; an edit after approval voids it


# ---- The siting run -------------------------------------------------------------


class Anchor(BaseModel):
    name: str  # from the model
    lat: float | None = None  # set by code (geocoding), never by the model
    lon: float | None = None


Cooling = Literal["evaporative", "hybrid", "closed_loop", "compare"]


class Brief(BaseModel):
    """What the user needs (docs/project.md §7). Anything ambiguous stays None and becomes a question."""

    region: str | None = None  # set by code: the published pack containing the pin
    anchor: Anchor | None = None
    max_distance_km: float | None = Field(None, gt=0, le=500)
    capacity_mw: float | None = Field(None, gt=0)
    online_year: int | None = None
    min_area_ha: float | None = Field(None, ge=0)
    cooling: Cooling | None = None
    water_source: Literal["municipal", "recycled", "compare"] | None = None
    no_potable_water_for_cooling: bool | None = None
    max_grid_distance_km: float | None = Field(None, gt=0)  # rule R5, only if the user states it
    priorities: list[str] | None = None  # stage-2 order; None = the region's default
    horizon_year: int = 2050
    heat_threshold_c: float = 32  # one of the pack's computed thresholds (27, 29.4, 32 °C); shown, never compared
    review_budget: int = Field(int(os.environ.get("SITING_REVIEW_BUDGET", "5")), ge=1, le=int(os.environ.get("SITING_REVIEW_BUDGET_MAX", "10")))
    clarify: list[str] = Field(default_factory=list)

    def missing(self) -> list[str]:
        """Required fields still unset, in the order the user would be asked."""
        required = {
            "anchor": self.anchor and self.anchor.lat is not None,
            "max_distance_km": self.max_distance_km,
            "capacity_mw": self.capacity_mw,
            "online_year": self.online_year,
            "min_area_ha": self.min_area_ha,
            "cooling": self.cooling,
        }
        return [name for name, value in required.items() if value in (None, False)]


Condition = dict[str, Any]  # {"above": 0}, {"at_least": 1}, {"is": true}, {"not_empty": true}


class RuleSpec(BaseModel):
    """One entry of rules.yaml's `rules`: a hard exclusion (stage 1)."""

    id: str
    question: str
    label: str
    fact: str
    excludes_if: Condition
    source: str
    only_if_brief_sets: str | None = None


class FlagSpec(BaseModel):
    id: str
    question: str
    label: str
    fact: str
    when: Condition
    source: str
    for_agent: str | None = Field(None, alias="for")


class MeasureSpec(BaseModel):
    id: str
    question: str
    label: str
    fact: str
    better: Literal["lower", "higher"]
    tolerance: float = 0


class RulesFile(BaseModel):
    """regions/<name>/rules.yaml."""

    rules: list[RuleSpec]
    flags: list[FlagSpec] = Field(default_factory=list)
    measures: list[MeasureSpec]
    default_priorities: list[str]


FunnelState = Literal["excluded", "dropped", "tradeoff", "shortlist"]


class Check(BaseModel):
    rule: str
    label: str
    passed: bool
    value: Any = None
    unit: str | None = None
    threshold: Any = None


class Flag(BaseModel):
    id: str
    label: str
    value: Any = None
    detail: list[str] = Field(default_factory=list)
    source: str


class SiteRecord(BaseModel):
    """A candidate in a run: the site record (docs/project.md §7) plus the run's own fields.

    Deterministic fields are written only by the funnel. The agents' fields
    (water_supply onwards) stay empty until the review writes them.
    """

    model_config = ConfigDict(extra="allow")

    id: str  # "S-07": short, for people
    parcel_id: str
    name: str
    lat: float
    lon: float
    source: str  # the parcel's OpenStreetMap URL
    area_ha: float
    district: str | None = None
    estate: str | None = None
    distance_km: float  # from the brief's anchor
    funnel_state: FunnelState
    rank: int | None = None  # within the trade-off set
    exclusions: dict[str, Any]
    water: dict[str, Any]
    hazards: dict[str, Any]
    power: dict[str, Any]
    flags: list[Flag] = Field(default_factory=list)
    facts: dict[str, Any] = Field(default_factory=dict)
    resilience: dict[str, Any] = Field(default_factory=dict)
    water_supply: list[dict] = Field(default_factory=list)
    policy: list[dict] = Field(default_factory=list)
    concerns: list[dict] = Field(default_factory=list)
    commitments: list[dict] = Field(default_factory=list)
    conflicts: list[dict] = Field(default_factory=list)
    verdict: Literal["advance", "conditional", "do_not_advance"] | None = None
    verdict_reasons: list[str] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"] | None = None
    open_questions: list[str] = Field(default_factory=list)
    review: dict[str, Any] = Field(default_factory=dict)  # status, critic rounds
    decision: dict[str, Any] | None = None  # the person's decision, kept apart from the AI verdict (D14)
    memo: dict[str, Any] | None = None  # for Advance and Conditional decisions
    provenance: dict[str, Any] = Field(default_factory=dict)


RunState = Literal["draft", "screening", "screened", "reviewing", "awaiting_decision", "decided", "done", "no_candidates", "failed"]


class SitingRun(BaseModel):
    """runs/{runId}: one brief and what became of it. Its sites and events are sub-collections."""

    id: str
    owner: str  # the signed-in user's uid; "local" on a developer's machine
    owner_name: str | None = None
    region: str
    region_version: int | None = None
    status: RunState = "draft"
    brief: Brief
    brief_messages: list[dict] = Field(default_factory=list)  # the Brief screen's conversation
    field_sources: dict[str, str] = Field(default_factory=dict)  # user | answered | default | fixed, per field
    stages: list[StageRecord] = Field(default_factory=list)  # Brief · Find candidates · Rules · Measurements · AI review · Your decision
    funnel: dict[str, Any] = Field(default_factory=dict)
    review_progress: dict[str, int] = Field(default_factory=dict)
    usage: dict[str, float] = Field(default_factory=dict)  # model calls, tokens, estimated cost
    options: dict[str, Any] = Field(default_factory=lambda: {"live_check": True})
    is_sample: bool = False
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)
