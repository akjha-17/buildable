"""Stage 0 for a new region: write region.yaml and a draft recipe from a state and a country (D35).

    python -m onboarding.define "Johor" "Malaysia"

Code does all of it; no model, and nobody types coordinates (docs/project.md §2):
1. Google's Geocoding API finds the place: its country, state and bounding box.
2. OpenStreetMap's geocoder (Nominatim) finds the state's boundary relation and level.
3. Geofabrik's index picks the smallest OpenStreetMap extract that covers it.
4. The files are written from templates, marked as such: region.yaml, recipe.yaml,
   rules.yaml and assumptions.yaml (reviewed at checkpoint B), an empty sources.yaml.
The scout (stage 1) then adds the jurisdiction's institutions to the recipe, and a
person approves it at checkpoint A.
"""

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.store import REPO
from onboarding.adapters import nominatim

GEOFABRIK_INDEX = "https://download.geofabrik.de/index-v1-nogeom.json"
TEMPLATES = Path(__file__).parent / "templates"


class CannotDefine(ValueError):
    pass


def slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z]+", "_", ascii_text.lower()).strip("_")[:30] or "region"


def geofabrik_extract(country_code: str, admin_code: str | None, cache: Path) -> dict:
    """The smallest Geofabrik extract for a state: its own if Geofabrik has one, else its country's."""
    import httpx

    from onboarding.adapters.osm_extract import use_os_certificates

    path = cache / "geofabrik-index.json"
    if not path.exists():
        use_os_certificates()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(httpx.get(GEOFABRIK_INDEX, timeout=60, headers={"User-Agent": nominatim.AGENT}).content)
    features = [f["properties"] for f in json.loads(path.read_text(encoding="utf-8"))["features"]]
    cc = country_code.upper()
    if admin_code:
        own = [f for f in features if f"{cc}-{admin_code.upper()}" in (f.get("iso3166-2") or [])]
        if own:
            return {"id": own[0]["id"], "url": own[0]["urls"]["pbf"], "covers": "the state itself"}
    countries = [f for f in features if cc in (f.get("iso3166-1:alpha2") or [])]
    if not countries:
        raise CannotDefine(f"Geofabrik has no extract for country {cc}")
    countries.sort(key=lambda f: (len(f.get("iso3166-1:alpha2") or []), f["id"].count("/")))
    best = countries[0]
    return {"id": best["id"], "url": best["urls"]["pbf"], "covers": f"the country file ({best.get('name')})"}


def define(state: str, country: str, requested_by: str, root: Path, request_id: str | None = None) -> dict:
    """Write a new region's files into root/<name>/. Returns what was written, for the API and the Build screen."""
    from app.geocode import geocode

    found = geocode(f"{state}, {country}", region=None)
    if not found:
        raise CannotDefine(f"Google's geocoder found nothing for '{state}, {country}'")
    place = next((p for p in found if p["kind"] == "administrative_area_level_1"), found[0])
    if not place.get("country"):
        raise CannotDefine(f"'{state}, {country}' is not inside a country Google knows")
    admin_name = place.get("admin_area") or state
    cache = REPO / ".build" / "_global"
    relation = nominatim.state_relation(admin_name, place.get("country_name") or country, place["country"], cache_dir=cache)
    if relation is None:
        raise CannotDefine(f"OpenStreetMap has no state or province boundary called '{admin_name}' in {country}")
    extract = geofabrik_extract(place["country"], place.get("admin_area_code"), cache)

    name = slug(admin_name)
    if (root / name / "region.yaml").exists() or (REPO / "regions" / name / "region.yaml").exists():
        name = f"{name}_{place['country'].lower()}"
    folder = root / name
    if (folder / "region.yaml").exists():
        raise CannotDefine(f"A region '{name}' already exists")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    bbox = relation["bbox"]

    region = {
        "name": name,
        "label": relation.get("name_en") or admin_name,
        "country": place["country"],
        "country_name": place.get("country_name") or country,
        "status": "draft",
        "version": 0,
        "origin": "admin_view",  # started from the admin view; published at stage 13 like any pack
        "requested_by": requested_by,
        "request_id": request_id,
        "defined_on": stamp,
        "defined_from": {"state": state, "country": country, "geocoded_as": place["name"]},
        "languages": ["en"],  # the scout adds the official languages
        "bbox": {k: round(v, 4) for k, v in bbox.items()},
        "camera": {"lat": round(relation["lat"], 5), "lon": round(relation["lon"], 5), "zoom": 8},
    }
    (folder / "region.yaml").write_text(
        f"# Region pack for {region['label']}: defined by code from \"{state}, {country}\" on {stamp[:10]}.\n"
        "# Built from the admin view; publishing (stage 13) makes it a published pack anyone can site in.\n" + yaml.safe_dump(region, sort_keys=False, allow_unicode=True),
        encoding="utf-8")

    recipe = {
        "osm": {"adapter": "osm_extract", "url": extract["url"]},
        "boundary": {"from": "osm", "relation": relation["relation"], "name": relation["name"],
                     "admin_level": relation["admin_level"], "district_admin_level": None},
        "protected_areas": {"osm_tags": ["boundary=protected_area", "boundary=national_park", "leisure=nature_reserve"],
                            "wdpa_designations": ["World Heritage Site (natural or mixed)", "Ramsar Site, Wetland of International Importance",
                                                  "UNESCO-MAB Biosphere Reserve"], "margin_km": 25},
        "substations": {"min_voltage_kv": 220, "margin_km": 25},
        "parcels": {"osm_tags": ["landuse=industrial"], "min_area_ha": 5},
        "earth_engine": {"water_baseline": "WRI/Aqueduct_Water_Risk/V4/baseline_annual", "water_future": "WRI/Aqueduct_Water_Risk/V4/future_annual",
                         "water_2050_column": "bau50_ws_x_r", "floods": "GLOBAL_FLOOD_DB/MODIS_EVENTS/V1", "land_cover": "ESA/WorldCover/v200",
                         "mangrove_class": 95, "tree_class": 10, "mangrove_buffer_m": 50, "wdpa": "WCMC/WDPA/current/polygons", "chunk": 200},
    }
    header = (f"# Recipe for {region['label']}: drafted by code from the place name on {stamp[:10]}.\n"
              f"# OpenStreetMap extract: Geofabrik '{extract['id']}' ({extract['covers']}). Boundary: OpenStreetMap relation\n"
              f"# {relation['relation']} ({relation.get('display_name', '')[:80]}). The district level is found by stage 2.\n"
              "# The scout (stage 1) adds the jurisdiction's institutions below; a person approves it all at checkpoint A.\n\n")
    (folder / "recipe.yaml").write_text(header + yaml.safe_dump(recipe, sort_keys=False, allow_unicode=True), encoding="utf-8")

    (folder / "rules.yaml").write_text((TEMPLATES / "rules.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    assumptions = (REPO / "regions" / "maharashtra" / "assumptions.yaml").read_text(encoding="utf-8")
    (folder / "assumptions.yaml").write_text(
        "# TEMPLATE assumptions, copied from the Maharashtra pack: water-use factors are not local facts, but the\n"
        "# cooling switch-over temperature and heat settings were chosen for Maharashtra. Reviewed at checkpoint B.\n\n" + assumptions,
        encoding="utf-8")
    (folder / "sources.yaml").write_text(
        "# Every document the agents may cite, one entry each. Nothing enters search unless a person approves it\n"
        "# at checkpoint B. The scout (stage 1) and the document collector (stage 7) propose them.\n\n[]\n", encoding="utf-8")
    return {"region": name, "folder": str(folder), "label": region["label"], "country": place["country"],
            "relation": relation["relation"], "admin_level": relation["admin_level"], "extract": extract, "bbox": region["bbox"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.define", description=__doc__.split("\n\n")[0])
    parser.add_argument("state")
    parser.add_argument("country")
    parser.add_argument("--by", default="local admin")
    parser.add_argument("--root", default=None, help="where to write the region (default: the local pack cache)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from app.packs import cache_dir

    try:
        result = define(args.state, args.country, args.by, Path(args.root) if args.root else cache_dir())
    except CannotDefine as error:
        print(f"Can't define it: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
