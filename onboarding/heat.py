"""Heat from NASA's downscaled CMIP6 projections (NASA/GDDP-CMIP6), at the dataset's own 0.25° cells.

For each climate model, period and threshold, Earth Engine counts the days a
year whose maximum temperature is above the threshold, and the degree-days above
it (how far above, summed over the year). The region's grid comes back as small
arrays (about a thousand cells for a state), so code then reads any point
locally: parcel facts (stage 9b) and hex layers (stage 10) use the same numbers.

Earth Engine's copy holds the historical runs and two scenarios, ssp245 and
ssp585; it has no ssp370 (checked 17 Oct 2026), so both are kept and the region
chooses which one the app shows.
"""

import json
import math
from pathlib import Path
from typing import Any

CELL = 0.25  # degrees: the dataset's grid
# The dataset's grid starts at 180°W, 90°N; boxes are snapped to it so cells line up exactly.
TRANSFORM = [CELL, 0, -180, 0, -CELL, 90]
NO_DATA = -9999


def tag(threshold: float) -> str:
    """29.4 -> "29p4": band names can't hold dots."""
    return f"{threshold:g}".replace(".", "p")


def box(bounds: tuple[float, float, float, float], margin_cells: int = 1) -> dict:
    """The outline's bounding box snapped outward to the 0.25° grid, with a margin of cells."""
    minx, miny, maxx, maxy = bounds
    west = math.floor(minx / CELL) * CELL - margin_cells * CELL
    south = math.floor(miny / CELL) * CELL - margin_cells * CELL
    east = math.ceil(maxx / CELL) * CELL + margin_cells * CELL
    north = math.ceil(maxy / CELL) * CELL + margin_cells * CELL
    return {"west": west, "south": south, "east": east, "north": north,
            "cols": round((east - west) / CELL), "rows": round((north - south) / CELL)}


def surface(dataset: str, model: str, scenario: str, years: tuple[int, int], thresholds: list[float]):
    """One model and period: days above and degree-days above each threshold, per year (an ee.Image)."""
    import ee

    first, last = years
    n_years = last - first + 1
    daily = (
        ee.ImageCollection(dataset)
        .filter(ee.Filter.eq("scenario", scenario))
        .filter(ee.Filter.eq("model", model))
        .filterDate(f"{first}-01-01", f"{last + 1}-01-01")
        .select("tasmax")  # kelvin
    )
    bands = []
    for t in thresholds:
        kelvin = t + 273.15
        bands.append(daily.map(lambda d, k=kelvin: d.gt(k)).sum().divide(n_years).rename(f"days_{tag(t)}"))
        bands.append(daily.map(lambda d, k=kelvin: d.subtract(k).max(0)).sum().divide(n_years).rename(f"dd_{tag(t)}"))
    return ee.Image.cat(bands)


def grid_request(image, grid: dict):
    """Ask for the box's cells as arrays: one small answer, no file export."""
    import ee

    rect = ee.Geometry.Rectangle([grid["west"], grid["south"], grid["east"], grid["north"]], "EPSG:4326", False)
    return image.reproject(crs="EPSG:4326", crsTransform=TRANSFORM).sampleRectangle(region=rect, defaultValue=NO_DATA)


def combine(per_model: dict[str, dict[str, list]], band_names: list[str]) -> dict[str, dict[str, list]]:
    """Median, min and max across models, cell by cell, rounded to 0.1."""
    import numpy as np

    out = {}
    for band in band_names:
        stack = np.array([per_model[m][band] for m in per_model], dtype=float)
        stack[stack <= NO_DATA + 1] = np.nan
        with np.errstate(all="ignore"):
            out[band] = {
                stat: np.round(np.nan_to_num(fn(stack, axis=0), nan=NO_DATA), 1).tolist()
                for stat, fn in (("median", np.nanmedian), ("min", np.nanmin), ("max", np.nanmax))
            }
    return out


class HeatGrid:
    """heat_grid.json in memory: read the value of any band at a point."""

    def __init__(self, data: dict):
        self.data = data
        self.grid = data["grid"]
        self.thresholds = data["thresholds_c"]
        self.periods = list(data["periods"])

    @classmethod
    def load(cls, path: Path) -> "HeatGrid | None":
        return cls(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else None

    def cell(self, lon: float, lat: float) -> tuple[int, int] | None:
        col = math.floor((lon - self.grid["west"]) / CELL)
        row = math.floor((self.grid["north"] - lat) / CELL)
        if 0 <= row < self.grid["rows"] and 0 <= col < self.grid["cols"]:
            return row, col
        return None

    def value(self, period: str, band: str, lon: float, lat: float, stat: str = "median") -> float | None:
        rc = self.cell(lon, lat)
        if rc is None:
            return None
        v = self.data["bands"][period][band][stat][rc[0]][rc[1]]
        return None if v is None or v <= NO_DATA + 1 else v

    def at(self, lon: float, lat: float) -> dict[str, Any]:
        """Every period, threshold and metric at a point: what a parcel's facts keep."""
        out: dict[str, Any] = {}
        for period in self.periods:
            out[period] = {}
            for t in self.thresholds:
                for metric in ("days", "dd"):
                    band = f"{metric}_{tag(t)}"
                    out[period][band] = {
                        s: self.value(period, band, lon, lat, s) for s in ("median", "min", "max")
                    }
        return out
