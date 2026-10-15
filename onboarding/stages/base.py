"""What a stage is, and what the runner hands it."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import yaml

from app.models import Recipe, RegionConfig, StageKind


class Emit(Protocol):
    def __call__(self, kind: str, summary: str, level: str = "detail", **detail: Any) -> None: ...


@dataclass
class StageContext:
    region: str
    pack_dir: Path  # regions/<name>: what people write (region.yaml, recipe.yaml)
    work_dir: Path  # .build/<name>: downloads and caches, never committed
    emit: Emit  # report progress; the runner stores it as an event
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def draft_dir(self) -> Path:
        """Pack files being built. Nothing here reaches regions/<name> until it is pulled."""
        return self.work_dir / "draft"

    def region_config(self) -> RegionConfig:
        return RegionConfig.model_validate(_yaml(self.pack_dir / "region.yaml"))

    def recipe(self) -> Recipe:
        return Recipe.model_validate(_yaml(self.pack_dir / "recipe.yaml"))


@dataclass
class StageResult:
    result: str  # one line for the stage row
    outputs: list[Path] = field(default_factory=list)  # files written under draft_dir
    facts: dict[str, Any] = field(default_factory=dict)  # counts and provenance


class CheckpointPending(Exception):
    """A checkpoint that a person has not signed off yet. The job stops here."""

    def __init__(self, run_status: str, waiting_for: str):
        super().__init__(waiting_for)
        self.run_status = run_status
        self.waiting_for = waiting_for


@dataclass(frozen=True)
class Stage:
    key: str
    number: str
    name: str
    kind: StageKind
    what: str
    # None = in the plan, not built yet.
    run: Callable[[StageContext], StageResult] | None = None
    # Everything the result depends on. Unchanged since the last build = skipped.
    # None = always run.
    fingerprint: Callable[[StageContext], dict[str, Any]] | None = None
    # Run options (ctx.options) that make this stage run even when unchanged.
    forced_by: tuple[str, ...] = ()


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
