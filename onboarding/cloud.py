"""A region build inside a Cloud Run Job: its pack and caches live in Cloud Storage (D35).

A container's disk is gone when it stops, so a build of a judge-defined region
pulls what it needs before it starts and pushes what changed after every stage:

    gs://<bucket>/<region>/pack/   the pack: region.yaml, recipe.yaml, approvals.yaml, rules.yaml,
                                   sources.yaml, and every file the stages wrote (layers too)
    gs://<bucket>/<region>/work/   caches: Earth Engine answers, fetched documents, state.json

The API reads the same pack folder, so a judge sees a stage's output as soon as it
is pushed. The OpenStreetMap extract itself is not kept: one build downloads it.
Maharashtra's pack lives in git and is built on a developer's machine.
"""

import logging
from pathlib import Path

from app import pack_store

log = logging.getLogger(__name__)
HUMAN_FILES = ["region.yaml", "recipe.yaml", "approvals.yaml", "rules.yaml", "assumptions.yaml", "sources.yaml", "REVIEW.md", "precedents.csv"]
WORK_FOLDERS = ["cache", "documents"]


def remote(region: str) -> bool:
    """True for a judge-defined region when the bucket is configured (deployed API, the job)."""
    from app.regions import REGIONS_DIR

    return bool(pack_store.bucket_name()) and not (REGIONS_DIR / region / "region.yaml").exists()


class LocalMirror:
    """The same idea on a laptop, with no bucket: a judge-defined region's pack folder gets each stage's outputs.

    Maharashtra's draft files reach regions/maharashtra only through `onboarding.pull` and a person's
    git diff; a region defined from the admin view has no git step, so its pack folder is the draft (D35).
    """

    def __init__(self, pack_dir: Path, work_dir: Path):
        self.pack_dir, self.draft = pack_dir, work_dir / "draft"
        self._copied: dict[str, float] = {}

    def push(self, *_args) -> None:
        import shutil

        if not self.draft.exists():
            return
        for path in self.draft.rglob("*"):
            if not path.is_file() or self._copied.get(str(path)) == path.stat().st_mtime:
                continue
            target = self.pack_dir / path.relative_to(self.draft)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            self._copied[str(path)] = path.stat().st_mtime


class Syncer:
    def __init__(self, region: str, pack_dir: Path, work_dir: Path):
        self.region, self.pack_dir, self.work_dir = region, pack_dir, work_dir
        self._sent: dict[str, float] = {}

    def pull(self) -> None:
        """Before the build: the pack, its draft files and the caches, from the bucket."""
        got = pack_store.download_folder(self.region, "pack", self.pack_dir)
        # The stages write into work/draft; the pack area holds their latest copy.
        drafted = pack_store.download_folder(self.region, "pack", self.work_dir / "draft")
        cached = pack_store.download_folder(self.region, "work", self.work_dir)
        log.info("pulled %s pack files, %s draft files, %s cache files", got, drafted, cached)
        for path in [*self.pack_dir.rglob("*"), *self.work_dir.rglob("*")]:
            if path.is_file():
                self._sent[str(path)] = path.stat().st_mtime  # already in the bucket

    def _changed(self, paths) -> dict[str, Path]:
        out = {}
        for relative, path in paths:
            if path.is_file() and self._sent.get(str(path)) != path.stat().st_mtime:
                out[relative] = path
        return out

    def push(self, *_args) -> None:
        """After a stage: every file that changed, to the bucket."""
        try:
            draft = self.work_dir / "draft"
            outputs = self._changed((p.relative_to(draft).as_posix(), p) for p in draft.rglob("*")) if draft.exists() else {}
            human = self._changed((name, self.pack_dir / name) for name in HUMAN_FILES)
            work = {}
            for folder in WORK_FOLDERS:
                base = self.work_dir / folder
                if base.exists():
                    work.update(self._changed((p.relative_to(self.work_dir).as_posix(), p) for p in base.rglob("*")))
            work.update(self._changed([("state.json", self.work_dir / "state.json")]))
            pack_store.upload(self.region, {**outputs, **human}, "pack")
            pack_store.upload(self.region, work, "work")
            for path in [*outputs.values(), *human.values(), *work.values()]:
                self._sent[str(path)] = path.stat().st_mtime
        except Exception as error:  # a failed push is retried after the next stage; it never fails the build
            log.warning("Pushing %s to the bucket failed: %s", self.region, error)
