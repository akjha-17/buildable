"""Judge-built region packs in Cloud Storage (D35), mirrored to a local folder.

    gs://<bucket>/<region>/pack/...    region.yaml, recipe.yaml, approvals.yaml, rules.yaml,
                                       sources.yaml, and every file the build wrote (layers/ too)
    gs://<bucket>/<region>/work/...    the build's caches (Earth Engine answers, state.json),
                                       so a resumed build doesn't ask again

Remote packs are on only when SITING_PACK_BUCKET is set (the deployed API and the
onboarding job). On a laptop it is unset and every pack is a folder in git.
"""

import json
import logging
import os
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)
_lock = threading.Lock()
_last_listing = 0.0
LIST_EVERY_SECONDS = 30
PACK_EVERY_SECONDS = 10  # a judge watching a build sees the job's latest files within this
_last_pack: dict[str, float] = {}


def bucket_name() -> str | None:
    return os.environ.get("SITING_PACK_BUCKET") or None


def _bucket():
    from google.cloud import storage

    return storage.Client().bucket(bucket_name())


def sync_remote_packs(force: bool = False) -> None:
    """Fetch every remote region's region.yaml (cheap), at most every 30 s."""
    global _last_listing
    if not bucket_name():
        return
    with _lock:
        if not force and time.monotonic() - _last_listing < LIST_EVERY_SECONDS:
            return
        _last_listing = time.monotonic()
    try:
        names = set()
        for blob in _bucket().list_blobs(match_glob="*/pack/region.yaml"):
            names.add(blob.name.split("/", 1)[0])
        for name in names:
            sync_remote_pack(name)
    except Exception as error:  # the map still shows the git packs
        log.warning("Listing remote packs failed: %s", error)


def sync_remote_pack(name: str, force: bool = False) -> bool:
    """Bring a remote pack's files down when they changed, at most every 10 s. True when the region exists remotely."""
    if not bucket_name():
        return False
    from app.packs import cache_dir

    folder = cache_dir() / name
    with _lock:
        recent = time.monotonic() - _last_pack.get(name, 0) < PACK_EVERY_SECONDS
        if recent and not force and (folder / "region.yaml").exists():
            return True
        _last_pack[name] = time.monotonic()
    manifest_path = folder / ".manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    found = False
    try:
        for blob in _bucket().list_blobs(prefix=f"{name}/pack/"):
            found = True
            relative = blob.name.removeprefix(f"{name}/pack/")
            if not relative or relative.endswith("/"):
                continue
            if manifest.get(relative) == blob.etag and (folder / relative).exists():
                continue
            target = folder / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            blob.download_to_filename(str(target))
            manifest[relative] = blob.etag
    except Exception as error:
        log.warning("Syncing remote pack %s failed: %s", name, error)
        return (folder / "region.yaml").exists()
    if found:
        folder.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return found and (folder / "region.yaml").exists()


def upload(name: str, files: dict[str, Path], area: str = "pack") -> int:
    """Upload local files to gs://bucket/<name>/<area>/<relative path>. Returns how many went up."""
    if not bucket_name():
        return 0
    bucket = _bucket()
    sent = 0
    for relative, path in files.items():
        if path.exists() and path.is_file():
            bucket.blob(f"{name}/{area}/{relative}").upload_from_filename(str(path))
            sent += 1
    return sent


def upload_folder(name: str, folder: Path, area: str, skip: tuple[str, ...] = ()) -> int:
    files = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()
             and not any(part in skip for part in p.relative_to(folder).parts)}
    return upload(name, files, area)


def download_folder(name: str, area: str, folder: Path) -> int:
    """Everything under gs://bucket/<name>/<area>/ into a local folder (missing or changed files only)."""
    if not bucket_name():
        return 0
    got = 0
    for blob in _bucket().list_blobs(prefix=f"{name}/{area}/"):
        relative = blob.name.removeprefix(f"{name}/{area}/")
        if not relative:
            continue
        target = folder / relative
        if target.exists() and target.stat().st_size == blob.size:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        blob.download_to_filename(str(target))
        got += 1
    return got


def write_text(name: str, relative: str, text: str, area: str = "pack") -> None:
    """Write one small file straight to the bucket (the API does this for approvals and new regions)."""
    if not bucket_name():
        raise RuntimeError("SITING_PACK_BUCKET is not set: remote packs are off on this machine")
    _bucket().blob(f"{name}/{area}/{relative}").upload_from_string(text, content_type="text/plain; charset=utf-8")


def read_text(name: str, relative: str, area: str = "pack", missing_ok: bool = False) -> str | None:
    """One small file straight from the bucket."""
    if not bucket_name():
        raise RuntimeError("SITING_PACK_BUCKET is not set: remote packs are off on this machine")
    blob = _bucket().blob(f"{name}/{area}/{relative}")
    if missing_ok and not blob.exists():
        return None
    return blob.download_as_bytes().decode("utf-8")


def remote_regions() -> list[str]:
    """Every region with a pack in the bucket."""
    if not bucket_name():
        return []
    return sorted({b.name.split("/", 1)[0] for b in _bucket().list_blobs(match_glob="*/pack/region.yaml")})
