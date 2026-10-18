"""The opening view's layer: water stress today and in 2050 across JAPAC, as large hexagons.

    python -m onboarding.global_layers

The app opens on 2050 water stress across Asia-Pacific, then flies to a region
(docs/project.md §3). WRI Aqueduct covers every country, so this view is honest
without any region pack. Earth Engine rasterises Aqueduct's basins onto a 0.25°
grid over the whole of JAPAC and returns it as arrays (three small answers, cached);
code then puts each grid cell into an H3 hexagon and keeps the median per hexagon.

Writes global/japac_water.json, which the API serves at /api/layers/japac.
Like every layer, basin scale: screening only.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.store import REPO
from onboarding.adapters import earth_engine

OUT = REPO / "global" / "japac_water.json"
WORK = REPO / ".build" / "_global"
BOX = {"west": 60.0, "south": -50.0, "east": 180.0, "north": 55.0}
CELL = 0.25
RESOLUTION = 3  # hexagons of about 12,000 km²: a continental view
COUNTRIES = "USDOS/LSIB_SIMPLE/2017"
# JAPAC as the opening view shows it: South, East and Southeast Asia and Oceania. Small
# disputed areas along these borders are kept so the map has no holes; that says nothing
# about the borders themselves.
JAPAC = [
    "India", "Pakistan", "Bangladesh", "Sri Lanka", "Nepal", "Bhutan", "Maldives",
    "China", "Hong Kong", "Macau", "Taiwan", "Japan", "Korea, South", "Korea, North", "Mongolia",
    "Burma", "Thailand", "Laos", "Cambodia", "Vietnam", "Malaysia", "Singapore", "Brunei",
    "Indonesia", "Philippines", "Timor-Leste",
    "Australia", "New Zealand", "Papua New Guinea", "Solomon Is", "Vanuatu", "Fiji", "New Caledonia",
    "Aksai Chin", "Demchok Area", "Dramana-Shakatoe Area", "IN-CH Small Disputed Areas", "Kalapani Area", "Siachen-Saltoro Area",
]
BASELINE = ("WRI/Aqueduct_Water_Risk/V4/baseline_annual", "bws_raw")
FUTURE = ("WRI/Aqueduct_Water_Risk/V4/future_annual", "bau50_ws_x_r")


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(prog="python -m onboarding.global_layers", description=__doc__.split("\n\n")[0]).parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import ee
    import h3
    import numpy as np

    earth_engine.init()
    rect = ee.Geometry.Rectangle([BOX["west"], BOX["south"], BOX["east"], BOX["north"]], "EPSG:4326", False)
    transform = [CELL, 0, -180, 0, -CELL, 90]
    countries = ee.FeatureCollection(COUNTRIES).filter(ee.Filter.inList("country_na", JAPAC))
    images = {
        "land": ee.Image(0).paint(countries, 1).rename("v"),
        "today": _basins(*BASELINE),
        "y2050": _basins(*FUTURE),
    }
    arrays = {}
    for name, image in images.items():
        key = {"q": "japac", "v": 1, "layer": name, "box": BOX, "cell": CELL, "countries": JAPAC,
               "dataset": {"today": BASELINE, "y2050": FUTURE}.get(name, COUNTRIES)}
        ask = lambda image=image: image.toFloat().reproject(crs="EPSG:4326", crsTransform=transform).sampleRectangle(region=rect, defaultValue=-9999).getInfo()["properties"]["v"]
        values, seconds, cached = earth_engine.cached_info(WORK, key, ask)
        arrays[name] = np.array(values, dtype=float)
        print(f"Earth Engine · {name}: {arrays[name].shape[0]} x {arrays[name].shape[1]} cells{' (cache)' if cached else f' ({seconds:.0f} s)'}")

    land = arrays["land"] == 1
    bins: dict[str, dict[str, list]] = {}
    rows, cols = land.shape
    for r in range(rows):
        lat = BOX["north"] - (r + 0.5) * CELL
        for c in range(cols):
            if not land[r, c]:
                continue
            lon = BOX["west"] + (c + 0.5) * CELL
            cell = h3.latlng_to_cell(lat, lon, RESOLUTION)
            slot = bins.setdefault(cell, {"today": [], "y2050": []})
            for period in ("today", "y2050"):
                v = arrays[period][r, c]
                if v >= 0:  # Aqueduct's no-data values are negative
                    slot[period].append(v)
    out_rows = []
    for cell, slot in sorted(bins.items()):
        today = round(float(np.median(slot["today"])), 3) if slot["today"] else None
        y2050 = round(float(np.median(slot["y2050"])), 3) if slot["y2050"] else None
        if today is not None or y2050 is not None:
            out_rows.append([cell, today, y2050])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "built": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "resolution": RESOLUTION,
        "columns": ["h3", "today", "y2050"],
        "rows": out_rows,
        "countries": JAPAC,
        "source": f"WRI Aqueduct 4.0: {BASELINE[0]} ({BASELINE[1]}) and {FUTURE[0]} ({FUTURE[1]}, business as usual); "
                  f"median of 0.25° cells per hexagon; land from {COUNTRIES}",
        "caveat": "Basin scale: screening only.",
        "unit": "withdrawals as a share of available supply",
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    worse = sum(1 for _, t, f in out_rows if t is not None and f is not None and f > t)
    print(f"{len(out_rows):,} hexagons of resolution {RESOLUTION}; {worse:,} get worse by 2050 -> {OUT.relative_to(REPO)} "
          f"({OUT.stat().st_size / 1e6:.2f} MB)")
    return 0


def _basins(dataset: str, column: str):
    import ee

    basins = ee.FeatureCollection(dataset).filterBounds(ee.Geometry.Rectangle([BOX["west"], BOX["south"], BOX["east"], BOX["north"]]))
    return basins.filter(ee.Filter.gte(column, 0)).reduceToImage([column], ee.Reducer.first()).rename("v")


if __name__ == "__main__":
    raise SystemExit(main())
