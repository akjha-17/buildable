"""A region defined from a place name (D35): code finds everything, writes the files, marks templates. No network."""

import json
from pathlib import Path

import pytest
import yaml

from app.models import Recipe, RegionConfig
from onboarding import define as definer


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    import app.geocode as geocode
    from onboarding.adapters import nominatim

    monkeypatch.setattr(geocode, "geocode", lambda place, region=None: [{
        "name": "Johor, Malaysia", "label": "Johor, Malaysia", "lat": 1.94, "lon": 103.36, "kind": "administrative_area_level_1",
        "country": "MY", "country_name": "Malaysia", "admin_area": "Johor", "admin_area_code": "01", "bbox": None}])
    monkeypatch.setattr(nominatim, "state_relation", lambda *a, **k: {
        "relation": 2939653, "name": "Johor", "name_en": None, "admin_level": 4,
        "bbox": {"south": 1.19, "west": 102.35, "north": 2.83, "east": 104.75}, "lat": 2.02, "lon": 103.31, "display_name": "Johor, Malaysia"})
    index = {"features": [
        {"properties": {"id": "asia", "iso3166-1:alpha2": [], "urls": {"pbf": "https://x/asia-latest.osm.pbf"}}},
        {"properties": {"id": "malaysia-singapore-brunei", "name": "Malaysia, Singapore, and Brunei", "iso3166-1:alpha2": ["MY", "SG", "BN"],
                        "urls": {"pbf": "https://x/malaysia-singapore-brunei-latest.osm.pbf"}}},
    ]}
    cache = tmp_path / "global"
    cache.mkdir()
    (cache / "geofabrik-index.json").write_text(json.dumps(index), encoding="utf-8")
    monkeypatch.setattr(definer, "REPO", tmp_path)
    (tmp_path / ".build" / "_global").mkdir(parents=True)
    (tmp_path / ".build" / "_global" / "geofabrik-index.json").write_text(json.dumps(index), encoding="utf-8")
    (tmp_path / "regions" / "maharashtra").mkdir(parents=True)
    (tmp_path / "regions" / "maharashtra" / "assumptions.yaml").write_text("wue_l_per_kwh: {evaporative: {value: 1.8, verified: true}}\n", encoding="utf-8")
    return tmp_path / "packs"


def test_a_state_and_a_country_become_a_draft_region(offline):
    result = definer.define("Johor", "Malaysia", "A Judge", offline, request_id="req-1")
    folder = offline / "johor"
    assert result["region"] == "johor" and result["relation"] == 2939653
    assert result["extract"]["id"] == "malaysia-singapore-brunei"  # the country's file: Geofabrik has no Johor one
    region = RegionConfig.model_validate(yaml.safe_load((folder / "region.yaml").read_text(encoding="utf-8")))
    assert region.status == "draft" and region.country == "MY" and region.model_extra["origin"] == "admin_view"
    assert region.model_extra["requested_by"] == "A Judge" and region.model_extra["request_id"] == "req-1"
    recipe = Recipe.model_validate(yaml.safe_load((folder / "recipe.yaml").read_text(encoding="utf-8")))
    assert recipe.boundary.relation == 2939653 and recipe.boundary.district_admin_level is None  # stage 2 finds it
    assert (folder / "rules.yaml").read_text(encoding="utf-8").startswith("# TEMPLATE")
    assert (folder / "assumptions.yaml").read_text(encoding="utf-8").startswith("# TEMPLATE")
    assert yaml.safe_load((folder / "sources.yaml").read_text(encoding="utf-8")) == []  # nothing approved yet


def test_names_are_plain_and_never_overwrite(offline):
    assert definer.slug("Pulau Pinang") == "pulau_pinang" and definer.slug("Île-de-France") == "ile_de_france"
    definer.define("Johor", "Malaysia", "A Judge", offline)
    second = definer.define("Johor", "Malaysia", "Another Judge", offline)
    assert second["region"] == "johor_my"  # the first one stays as it was
