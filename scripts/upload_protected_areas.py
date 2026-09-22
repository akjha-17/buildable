"""Upload a region's protected_areas.geojson to Earth Engine as a table asset.

The screening code reads the asset, not the file, so every check (API, MCP tools,
batch screening) goes through the same Earth Engine code path.

    python scripts/upload_protected_areas.py maharashtra

Re-running replaces the asset. The export runs as an Earth Engine task; this script
waits for it to finish.
"""

import json
import sys
import time
from pathlib import Path

import ee
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main(region: str) -> None:
    pack = ROOT / "regions" / region
    cfg = yaml.safe_load((pack / "region.yaml").read_text(encoding="utf-8"))["protected_areas"]
    asset_id = cfg["ee_asset"]
    project = asset_id.split("/")[1]

    ee.Initialize(project=project)
    geojson = json.loads((pack / cfg["file"]).read_text(encoding="utf-8"))
    table = ee.FeatureCollection(geojson)
    print(f"{len(geojson['features'])} features -> {asset_id}")

    try:
        ee.data.deleteAsset(asset_id)
        print("replaced the existing asset")
    except ee.EEException:
        pass  # first upload

    task = ee.batch.Export.table.toAsset(
        collection=table, description=f"{region}_protected_areas", assetId=asset_id
    )
    task.start()
    while task.active():
        print("  export running...")
        time.sleep(10)
    status = task.status()
    if status["state"] != "COMPLETED":
        raise SystemExit(f"Export failed: {status.get('error_message', status)}")
    size = ee.FeatureCollection(asset_id).size().getInfo()
    print(f"done: {size} features in {asset_id}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "maharashtra")
