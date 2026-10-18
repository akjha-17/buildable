"""Extract national parks and wildlife sanctuaries from OpenStreetMap into a region pack.

Why: the public WDPA in Earth Engine omits India's ~900 national protected areas
(India restricts them), so a site inside Sanjay Gandhi National Park would pass
screening. OpenStreetMap has the boundaries. See docs/project.md section 5.

Run once, then review the printed list and commit the output:
    python scripts/build_protected_areas.py maharashtra [--mirror]

Writes:
    regions/<region>/protected_areas.geojson          used by stage 1 (after upload)
    regions/<region>/esz/osm_esz_unverified.geojson   eco-sensitive zones, NOT used
                                                       until checked against the gazette
Data (c) OpenStreetMap contributors, ODbL.
"""

import json
import re
import sys
import time
from datetime import date
from pathlib import Path

import requests
import yaml
from shapely.geometry import LineString, MultiPolygon, Polygon, mapping
from shapely.ops import polygonize, unary_union

try:  # Use the Windows/macOS certificate store (needed behind TLS-inspecting networks).
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass

# Public Overpass servers throttle and time out under load, so retry. Mirrors can
# lag the main server by months, so a mirror is used only with --mirror, and the
# data timestamp is recorded on every feature either way.
MAIN_URL = "https://overpass-api.de/api/interpreter"
MIRROR_URL = "https://overpass.kumi.systems/api/interpreter"
ROOT = Path(__file__).resolve().parents[1]

ESZ_NAME = re.compile(r"\bESZ\b|eco[- ]?sensitive", re.IGNORECASE)
PA_NAME = re.compile(
    r"\b(WLS|wildlife sanctuary|bird sanctuary|sanctuary|national ?park|tiger reserve)\b",
    re.IGNORECASE,
)


def classify(tags: dict) -> str | None:
    """Deterministic rule for what counts. Returns 'protected_area', 'esz', or None (ignored)."""
    name = tags.get("name", "")
    title = tags.get("protection_title", "")
    if ESZ_NAME.search(name) or ESZ_NAME.search(title):
        return "esz"
    if "corridor" in name.lower():
        return None  # corridors are not notified protected areas
    if tags.get("boundary") == "national_park":
        return "protected_area"
    if tags.get("protect_class") in {"1", "2", "4"} and name:  # IUCN Ia, II, IV
        return "protected_area"
    if PA_NAME.search(name):
        return "protected_area"
    return None  # unnamed shapes, parks, zoos, heritage sites, catchments, reserved forests


def category(tags: dict) -> str:
    name = tags.get("name", "").lower()
    if "tiger reserve" in name:
        return "tiger reserve"
    if tags.get("boundary") == "national_park" or "national park" in name:
        return "national park"
    return "wildlife sanctuary"


def _rings(ways: list[list[dict]]):
    lines = [LineString([(p["lon"], p["lat"]) for p in w]) for w in ways if len(w) >= 2]
    return list(polygonize(unary_union(lines))) if lines else []


def to_geometry(el: dict):
    if el["type"] == "way":
        pts = [(p["lon"], p["lat"]) for p in el.get("geometry", [])]
        return Polygon(pts) if len(pts) >= 4 and pts[0] == pts[-1] else None
    outers = [m["geometry"] for m in el.get("members", []) if m["type"] == "way" and m.get("role") != "inner" and "geometry" in m]
    inners = [m["geometry"] for m in el.get("members", []) if m["type"] == "way" and m.get("role") == "inner" and "geometry" in m]
    shape = unary_union(_rings(outers))
    if inners:
        shape = shape.difference(unary_union(_rings(inners)))
    return shape if not shape.is_empty else None


def fetch(bbox: dict, url: str) -> tuple[list[dict], str]:
    """Returns (elements, timestamp of the OpenStreetMap data the server holds)."""
    b = f'{bbox["south"]},{bbox["west"]},{bbox["north"]},{bbox["east"]}'
    query = f"""
    [out:json][timeout:300];
    (
      relation["boundary"~"^(protected_area|national_park)$"]({b});
      way["boundary"~"^(protected_area|national_park)$"]({b});
      relation["leisure"="nature_reserve"]({b});
      way["leisure"="nature_reserve"]({b});
    );
    out geom;
    """
    for attempt in range(4):
        try:
            r = requests.post(
                url,
                data={"data": query},
                timeout=400,
                headers={"User-Agent": "siting-under-constraint/0.1 (hackathon prototype)"},
            )
            r.raise_for_status()
            body = r.json()
            return body["elements"], body.get("osm3s", {}).get("timestamp_osm_base", "unknown")
        except requests.RequestException as e:
            wait = 30 * (attempt + 1)
            print(f"  {url} failed ({e}); retrying in {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise SystemExit(f"{url} kept failing. Try later, or pass --mirror (older data).")


def main(region: str, url: str) -> None:
    pack = ROOT / "regions" / region
    cfg = yaml.safe_load((pack / "region.yaml").read_text(encoding="utf-8"))
    retrieved = date.today().isoformat()

    elements, osm_timestamp = fetch(cfg["bbox"], url)
    print(f"server: {url}\nOpenStreetMap data as of: {osm_timestamp}\n")

    out = {"protected_area": [], "esz": []}
    ignored, broken = [], []
    for el in elements:
        tags = el.get("tags", {})
        kind = classify(tags)
        if kind is None:
            ignored.append(tags.get("name", f'(unnamed {el["type"]} {el["id"]})'))
            continue
        geom = to_geometry(el)
        if geom is None or not isinstance(geom, (Polygon, MultiPolygon)):
            broken.append(tags.get("name", el["id"]))
            continue
        geom = geom.buffer(0).simplify(0.00005)  # repair self-intersections; ~5 m tolerance
        props = {
            "name": tags.get("name"),
            "category": category(tags) if kind == "protected_area" else "eco-sensitive zone",
            "source": "OpenStreetMap",
            "source_url": f'https://www.openstreetmap.org/{el["type"]}/{el["id"]}',
            "retrieved": retrieved,
            "osm_data_as_of": osm_timestamp,
            "licence": "ODbL, (c) OpenStreetMap contributors",
            "verified": False,
        }
        out[kind].append({"type": "Feature", "properties": props, "geometry": mapping(geom)})

    def write(path: Path, feats: list) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        feats.sort(key=lambda f: f["properties"]["name"])
        path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
        print(f"wrote {len(feats):3d} features -> {path.relative_to(ROOT)}")

    write(pack / cfg["protected_areas"]["file"], out["protected_area"])
    write(pack / "esz" / "osm_esz_unverified.geojson", out["esz"])

    print("\nprotected areas:", ", ".join(f["properties"]["name"] for f in out["protected_area"]))
    print("\neco-sensitive zones (not used in screening):", ", ".join(f["properties"]["name"] for f in out["esz"]))
    print(f"\nignored ({len(ignored)}):", ", ".join(sorted(ignored)))
    if broken:
        print(f"\nCOULD NOT BUILD A POLYGON ({len(broken)}):", ", ".join(map(str, broken)))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "maharashtra", MIRROR_URL if "--mirror" in sys.argv else MAIN_URL)
