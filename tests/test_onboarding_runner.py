"""The stage runner, tested with stand-in stages: no network, no real data.

What must hold: stages run in order and each leaves a record; a checkpoint stops
the build until a person signs off, and resuming does not redo finished work;
unchanged stages are skipped; a failure is recorded and can be resumed.
"""

from datetime import timedelta
from pathlib import Path

import pytest

from app.models import OnboardingRun, now
from app.store import LocalStore
from onboarding import run as runner
from onboarding.approvals import approval_for, approve, text_sha256
from onboarding.stages.base import CheckpointPending, Stage, StageContext, StageResult

REGION_YAML = """
name: demo
label: Demo
country: IND
languages: [en]
bbox: {south: 0, west: 0, north: 1, east: 1}
camera: {lat: 0.5, lon: 0.5}
"""


class Build:
    """A throwaway region, a store and a plan of stand-in stages."""

    def __init__(self, tmp_path: Path):
        self.regions = tmp_path / "regions"
        self.pack = self.regions / "demo"
        self.pack.mkdir(parents=True)
        (self.pack / "region.yaml").write_text(REGION_YAML, encoding="utf-8")
        (self.pack / "input.txt").write_text("one", encoding="utf-8")
        self.work = tmp_path / "build"
        self.store = LocalStore(tmp_path / "runs")
        self.calls: list[str] = []
        self.fail = False
        self.stages = [
            Stage("s00", "0", "Define", "person", "", run=self._step("s00")),
            Stage("s01", "1", "Scout", "agent", ""),  # not built
            Stage("cpA", "A", "Approve", "person", "", run=self._checkpoint),
            Stage("s02", "2", "Copy", "code", "", run=self._copy, fingerprint=self._copy_inputs),
            Stage("s03", "3", "Flaky", "code", "", run=self._flaky),
        ]

    def _step(self, key: str):
        def run(ctx: StageContext) -> StageResult:
            self.calls.append(key)
            return StageResult(result=f"{key} ok")

        return run

    def _checkpoint(self, ctx: StageContext) -> StageResult:
        self.calls.append("cpA")
        if not (ctx.pack_dir / "signed").exists():
            raise CheckpointPending("awaiting_recipe_approval", "sign it")
        return StageResult(result="signed")

    def _copy_inputs(self, ctx: StageContext) -> dict:
        return {"input": (ctx.pack_dir / "input.txt").read_text(encoding="utf-8")}

    def _copy(self, ctx: StageContext) -> StageResult:
        self.calls.append("s02")
        ctx.draft_dir.mkdir(parents=True, exist_ok=True)
        out = ctx.draft_dir / "copy.txt"
        out.write_text((ctx.pack_dir / "input.txt").read_text(encoding="utf-8"), encoding="utf-8")
        ctx.emit("output", "Wrote copy.txt")
        return StageResult(result="copied", outputs=[out], facts={"n": 1})

    def _flaky(self, ctx: StageContext) -> StageResult:
        self.calls.append("s03")
        if self.fail:
            raise ValueError("boom")
        return StageResult(result="fine")

    def sign(self) -> None:
        (self.pack / "signed").write_text("", encoding="utf-8")

    def run(self, **kwargs) -> OnboardingRun:
        return runner.execute(
            "demo", store=self.store, stages=self.stages, regions_dir=self.regions, work_root=self.work, **kwargs
        )

    def statuses(self, run: OnboardingRun) -> dict[str, str]:
        return {s.key: s.status for s in self.store.list_stages(run.id)}


@pytest.fixture
def build(tmp_path: Path) -> Build:
    return Build(tmp_path)


def test_stops_at_the_checkpoint_until_signed(build: Build):
    run = build.run()

    assert run.status == "awaiting_recipe_approval"
    assert run.waiting_for == "sign it"
    assert build.statuses(run) == {
        "s00": "done", "s01": "not_built", "cpA": "waiting", "s02": "pending", "s03": "pending",
    }
    assert build.calls == ["s00", "cpA"]  # nothing past the checkpoint ran


def test_resume_continues_without_redoing_finished_stages(build: Build):
    first = build.run()
    build.sign()
    build.calls.clear()

    run = build.run(resume=first.id)

    assert run.id == first.id
    assert build.calls == ["cpA", "s02", "s03"]  # s00 was done; it is not run again
    assert build.statuses(run) == {
        "s00": "done", "s01": "not_built", "cpA": "done", "s02": "done", "s03": "done",
    }
    assert run.status == "partial"  # honest: the scout is not built


def test_unchanged_stage_is_skipped_and_changed_input_reruns_it(build: Build):
    build.sign()
    build.run()
    build.calls.clear()

    second = build.run()
    assert "s02" not in build.calls
    copy = next(s for s in build.store.list_stages(second.id) if s.key == "s02")
    assert copy.status == "skipped"
    assert copy.outputs[0].path == "copy.txt" and copy.facts == {"n": 1}  # still shown

    (build.pack / "input.txt").write_text("two", encoding="utf-8")
    build.run()
    assert "s02" in build.calls


def test_stage_reruns_when_its_output_was_deleted_or_forced(build: Build):
    build.sign()
    build.run()

    (build.work / "demo" / "draft" / "copy.txt").unlink()
    build.calls.clear()
    build.run()
    assert "s02" in build.calls

    build.calls.clear()
    build.run(force=True)
    assert "s02" in build.calls


def test_failure_is_recorded_and_resume_retries_the_failed_stage(build: Build):
    build.sign()
    build.fail = True

    run = build.run()

    assert run.status == "failed"
    flaky = next(s for s in build.store.list_stages(run.id) if s.key == "s03")
    assert flaky.status == "failed" and flaky.error == "ValueError: boom"
    errors = [e for e in build.store.list_events(run.id) if e.kind == "error"]
    assert errors and errors[0].level == "headline" and "boom" in errors[0].summary

    build.fail = False
    build.calls.clear()
    run = build.run(resume=run.id)
    assert build.calls == ["s03"]
    assert build.statuses(run)["s03"] == "done"


def test_single_stage_and_from_stage(build: Build):
    build.sign()
    run = build.run(only="2")
    assert build.calls == ["s02"]
    assert build.statuses(run)["s00"] == "pending"
    assert run.status == "partial"

    build.calls.clear()
    build.run(from_stage="A", force=True)
    assert build.calls == ["cpA", "s02", "s03"]


def test_one_build_per_region_at_a_time(build: Build):
    live = OnboardingRun(id="live", region="demo", status="running")
    build.store.create_run(live)
    with pytest.raises(runner.BuildAlreadyRunning):
        build.run()

    # A job that stopped writing is treated as dead, so it does not block forever.
    build.store.create_run(live.model_copy(update={"updated_at": now() - timedelta(minutes=5)}))
    build.sign()
    assert build.run().status == "partial"


def test_events_are_numbered_and_readable_from_a_position(build: Build):
    build.sign()
    run = build.run()

    events = build.store.list_events(run.id)
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    assert build.store.list_events(run.id, after=events[2].seq) == events[3:]
    assert events[-1].kind == "stage" and events[-1].level == "headline"

    # A second store, as the API process has, continues the numbering on resume.
    again = LocalStore(build.store.dir.parent)
    resumed = runner.execute(
        "demo", store=again, stages=build.stages, regions_dir=build.regions, work_root=build.work, resume=run.id
    )
    seqs = [e.seq for e in again.list_events(resumed.id)]
    assert seqs == list(range(1, len(seqs) + 1)) and len(seqs) > len(events)


def test_approval_is_void_once_the_file_changes(tmp_path: Path):
    recipe = tmp_path / "recipe.yaml"
    recipe.write_text("osm: {url: a}\n", encoding="utf-8")
    assert approval_for(tmp_path, "recipe") is None

    approve(tmp_path, "recipe", by="  Asha   Rao ")
    approval = approval_for(tmp_path, "recipe")
    assert approval is not None and approval.by == "Asha Rao"

    # Windows line endings are the same content, so the approval still holds.
    recipe.write_bytes(b"osm: {url: a}\r\n")
    assert text_sha256(recipe) == approval.sha256
    assert approval_for(tmp_path, "recipe") is not None

    recipe.write_text("osm: {url: b}\n", encoding="utf-8")
    assert approval_for(tmp_path, "recipe") is None

    with pytest.raises(ValueError):
        approve(tmp_path, "recipe", by="   ")


def test_a_stop_between_stages_ends_the_build_and_it_can_be_continued(build: Build):
    """A person pressed Stop while stage 0 worked: nothing after it runs, and continuing picks up from there."""
    def stop_after_define(ctx: StageContext) -> StageResult:
        build.calls.append("s00")
        build.store.update_run(ctx.options["run_id"], stop_requested=True, stopped_by="Asha")
        return StageResult(result="s00 ok")

    build.stages[0] = Stage("s00", "0", "Define", "person", "", run=stop_after_define)
    run = build.run()
    assert run.status == "stopped" and run.finished_at is not None
    assert build.calls == ["s00"]
    assert build.statuses(run)["cpA"] == "pending"
    assert "stopped by Asha" in build.store.list_events(run.id)[-1].summary


def test_a_build_stopped_before_its_container_came_up_does_nothing(build: Build):
    queued = OnboardingRun(id="2026-10-18-q1", region="demo", status="queued", stop_requested=True)
    build.store.create_run(queued)
    run = build.run(run_id=queued.id)
    assert run.status == "queued" and build.calls == []
