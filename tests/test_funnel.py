"""The funnel on a hand-made pack: six parcels near one point, facts chosen to exercise each step.

What must hold: the same brief gives the same result; every rule is recorded for
an excluded site (D8); a dominated site names who beats it; R5 applies only when
the brief sets it; the circle and the area floor pick the candidates.
"""

import yaml
from shapely.geometry import box

from app.models import Anchor, Brief, RulesFile
from app.regions import REGIONS_DIR, Pack
from app.screening.funnel import BriefIncomplete, run_funnel
from onboarding import geo

CRS = "EPSG:32643"
RULES = RulesFile.model_validate(yaml.safe_load((REGIONS_DIR / "maharashtra" / "rules.yaml").read_text(encoding="utf-8")))


def facts(water_today=0.2, water_2050=0.3, grid_km=2.0, within_10km=3, floods=0, mangrove=False, pa_share=0.0, forest=0.0):
    return {
        "protected_areas": {"inside": [{"name": "Park", "share": pa_share}] if pa_share else [], "nearest": {"name": "Park", "km": 15.0}},
        "eco_sensitive_zones": {"inside": [], "nearest": {"name": "Zone", "km": 20.0}},
        "grid": {"nearest": {"name": "S", "kv": 400, "km": grid_km}, "within_10km": within_10km, "within_10km_400kv": 1},
        "water": {"baseline": {"basin": 1, "value": water_today, "label": "x"}, "y2050": {"basin": 1, "value": water_2050, "label": "y"}},
        "floods": {"flood_events_max": floods, "flooded_share": 0.0},
        "land_cover": {"mangrove_within_buffer": mangrove, "tree_share": 0.05},
        "forest_land": {"share": forest, "areas": [{"name": "RF", "designation": "Reserve Forest", "share": forest}] if forest else []},
        "wdpa_other": [],
    }


def parcel(pid: str, x: float, area_ha: float = 50):
    shape = box(73 + x, 19.0, 73 + x + 0.005, 19.005)
    return {
        "id": pid,
        "properties": {"id": pid, "area_ha": area_ha, "district": "Raigad", "estate": None, "lat": 19.0025, "lon": 73 + x, "source_url": f"https://osm/{pid}"},
        "geometry": shape,
        "geometry_m": geo.to_metres(shape, CRS),
    }


def make_pack() -> Pack:
    parcels = [
        parcel("p-best", 0.00),
        parcel("p-worse", 0.01),  # worse than p-best on every measure: dropped
        parcel("p-trade", 0.02),  # better water, worse grid than p-best: a trade-off
        parcel("p-flood", 0.03),  # fails R4
        parcel("p-small", 0.04, area_ha=10),  # below the brief's floor
        parcel("p-far", 1.50),  # outside a 50 km circle
    ]
    all_facts = {
        "p-best": facts(water_2050=0.30, grid_km=1.0, within_10km=4, forest=0.4),
        "p-worse": facts(water_today=0.25, water_2050=0.40, grid_km=3.0, within_10km=2),
        "p-trade": facts(water_today=0.10, water_2050=0.15, grid_km=8.0, within_10km=1),
        "p-flood": facts(floods=2, mangrove=True),
        "p-small": facts(),
        "p-far": facts(),
    }
    return Pack("test", {"status": "published", "version": 1}, RULES, parcels, all_facts, {}, CRS)


def brief(**changes) -> Brief:
    base = {"anchor": Anchor(name="Here", lat=19.0, lon=73.0), "max_distance_km": 50, "min_area_ha": 40, "review_budget": 5}
    return Brief(**{**base, **changes})


def by_parcel(result) -> dict:
    return {s.parcel_id: s for s in result.sites}


def test_candidates_are_inside_the_circle_and_big_enough():
    sites = by_parcel(run_funnel(brief(), make_pack()))
    assert set(sites) == {"p-best", "p-worse", "p-trade", "p-flood"}


def test_every_rule_is_recorded_for_an_excluded_site():
    site = by_parcel(run_funnel(brief(), make_pack()))["p-flood"]
    assert site.funnel_state == "excluded"
    checks = {c["rule"]: c["passed"] for c in site.exclusions["checks"]}
    assert checks == {"R1": True, "R2": True, "R3": False, "R4": False}  # both failures listed; R5 not set


def test_dominated_site_names_who_beats_it_and_tradeoffs_stay():
    sites = by_parcel(run_funnel(brief(), make_pack()))
    assert sites["p-worse"].funnel_state == "dropped"
    assert sites["p-worse"].resilience["dominated_by"] == [sites["p-best"].id]
    assert {sites["p-best"].funnel_state, sites["p-trade"].funnel_state} == {"shortlist"}


def test_priorities_order_the_trade_off_set():
    water_first = by_parcel(run_funnel(brief(priorities=["water_2050"]), make_pack()))
    grid_first = by_parcel(run_funnel(brief(priorities=["grid_km"]), make_pack()))
    assert water_first["p-trade"].rank == 1 and water_first["p-best"].rank == 2
    assert grid_first["p-best"].rank == 1 and grid_first["p-trade"].rank == 2


def test_review_budget_cuts_the_trade_off_set_and_every_site_in_it_is_reviewed():
    result = run_funnel(brief(review_budget=1, priorities=["grid_km"]), make_pack())
    sites = by_parcel(result)
    assert sites["p-best"].funnel_state == "shortlist"
    # Unbeaten but below the top N: ranked lower, never left in the trade-off set unreviewed.
    assert sites["p-trade"].funnel_state == "dropped"
    assert sites["p-trade"].resilience["outranked"] is True
    assert sites["p-trade"].resilience["dominated_by"] == []
    assert sites["p-trade"].rank == 2
    assert result.counts["tradeoff"] == result.counts["shortlist"] == 1
    assert result.counts["outranked"] == 1
    assert not any(s.funnel_state == "tradeoff" for s in result.sites)


def test_grid_rule_applies_only_when_the_brief_sets_it():
    without = by_parcel(run_funnel(brief(), make_pack()))
    assert "R5" not in {c["rule"] for c in without["p-trade"].exclusions["checks"]}
    with_limit = by_parcel(run_funnel(brief(max_grid_distance_km=5), make_pack()))
    assert with_limit["p-trade"].funnel_state == "excluded"
    assert {c["rule"]: c["passed"] for c in with_limit["p-trade"].exclusions["checks"]}["R5"] is False


def test_flags_never_exclude():
    site = by_parcel(run_funnel(brief(), make_pack()))["p-best"]
    assert site.funnel_state == "shortlist"
    assert [f.id for f in site.flags] == ["forest_land"]


def test_same_brief_same_result():
    first = run_funnel(brief(), make_pack())
    second = run_funnel(brief(), make_pack())
    key = lambda r: [(s.id, s.parcel_id, s.funnel_state, s.rank, s.resilience["dominated_by"]) for s in r.sites]
    assert key(first) == key(second)
    assert first.counts == {"candidates": 4, "passed_rules": 3, "excluded": 1, "dropped": 1, "outranked": 0, "tradeoff": 2,
                            "shortlist": 2}


def test_brief_without_place_or_radius_is_refused():
    import pytest

    with pytest.raises(BriefIncomplete):
        run_funnel(Brief(max_distance_km=50), make_pack())
    with pytest.raises(BriefIncomplete):
        run_funnel(brief(priorities=["sunshine"]), make_pack())
