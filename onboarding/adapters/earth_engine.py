"""Earth Engine at build time: a few calls per region, cached by what was asked.

Every call here is keyed by its inputs. Asking the same thing twice (a rerun of
a stage with the same parcels and the same dataset) reads the answer from disk
and spends no Earth Engine compute.
"""

import hashlib
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "aibuilder2026")
_ready = False


def init() -> None:
    global _ready
    if _ready:
        return
    from onboarding.adapters.osm_extract import use_os_certificates

    use_os_certificates()
    import ee

    ee.Initialize(project=PROJECT)
    _ready = True


def geometry(shapely_geometry: Any):
    """A shapely geometry as an Earth Engine geometry (longitude/latitude, geodesic)."""
    import ee
    from shapely.geometry import mapping

    return ee.Geometry(json.loads(json.dumps(mapping(shapely_geometry))))


def cached_info(work_dir: Path, key: dict, compute: Callable[[], Any]) -> tuple[Any, float, bool]:
    """(value, seconds spent, came from cache). `key` must name everything the answer depends on."""
    digest = hashlib.sha256(json.dumps(key, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    path = work_dir / "cache" / "ee" / f"{digest}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")), 0.0, True
    init()
    started = time.monotonic()
    value = _with_retries(compute)
    seconds = time.monotonic() - started
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return value, seconds, False


def _with_retries(compute: Callable[[], Any], attempts: int = 3) -> Any:
    # Earth Engine answers "too many concurrent aggregations" or a timeout under
    # load; waiting and asking again is the documented remedy.
    for attempt in range(attempts):
        try:
            return compute()
        except Exception as error:  # ee.EEException has no finer types to catch
            message = str(error).lower()
            retryable = "too many" in message or "timed out" in message or "deadline" in message or "503" in message
            if not retryable or attempt == attempts - 1:
                raise
            time.sleep(10 * (attempt + 1))
