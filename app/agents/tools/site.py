"""Tools over this site's deterministic facts. Code does every number; the model only asks.

Each review session holds one site, so the tools take no site id: an agent can
only ever read the site it was given. Every number returned is also recorded in
the session (`tool_numbers`), so the citation check can confirm that a number in
the verdict came from a tool and not from the model.
"""

import csv
import math
from functools import lru_cache
from typing import Any

import yaml
from google.adk.tools import ToolContext

from app.regions import load_region


def _site(tool_context: ToolContext) -> dict:
    return tool_context.state["site"]


def _flatten(prefix: str, value, out: dict) -> dict:
    if isinstance(value, dict):
        for key, item in value.items():
            _flatten(f"{prefix}.{key}", item, out)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            _flatten(f"{prefix}.{i}", item, out)
    else:
        out[prefix] = value
    return out


def _remember(tool_context: ToolContext, name: str, values: dict) -> dict:
    # One key per agent: the specialists run in parallel and share the session's state.
    key = f"tool_numbers_{tool_context.agent_name}"
    numbers = dict(tool_context.state.get(key) or {})
    for field, value in values.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            numbers[f"{name}.{field}"] = value
    tool_context.state[key] = numbers
    return values


def site_facts(tool_context: ToolContext) -> dict:
    """The site under review: where it is, how big, every hard rule's result, and the flags raised.

    Use this first. Flags (forest land, eco-sensitive areas, tree cover, a nearby
    protected area) never exclude a site: they are obligations to explain.
    """
    site = _site(tool_context)
    facts = {
        "id": site["id"],
        "name": site["name"],
        "district": site.get("district"),
        "area_ha": site["area_ha"],
        "distance_from_brief_anchor_km": site["distance_km"],
        "openstreetmap_source": site["source"],
        "hard_rules": site["exclusions"]["checks"],
        "nearest_protected_area": site["exclusions"]["protected_area"],
        "flags": [{"id": f["id"], "label": f["label"], "detail": f.get("detail", []), "source": f["source"]} for f in site.get("flags", [])],
        "code_rank_in_trade_off_set": site.get("rank"),
    }
    # Its numbers count as tool output too: an area or a distance quoted in the verdict came from code.
    _remember(tool_context, "site_facts", _flatten("site", facts, {}))
    return facts


def water_stress(tool_context: ToolContext) -> dict:
    """Water stress at the site's river basin today and in 2050 (WRI Aqueduct, business-as-usual scenario).

    Values are ratios of water withdrawn to water available: above 0.4 is high,
    above 0.8 extremely high. Basin scale: screening only, never a parcel-level fact.
    """
    water = _site(tool_context)["water"]
    return _remember(tool_context, "water_stress", {
        "today": water.get("baseline_stress"),
        "today_label": water.get("label_today"),
        "y2050": water.get("projected_2050"),
        "y2050_label": water.get("label_2050"),
        "scenario": "business as usual (Aqueduct bau, SSP3-RCP7.0)",
        "source": "WRI Aqueduct 4.0",
        "caveat": "basin-level; screening only",
    })


def heat_days(tool_context: ToolContext) -> dict:
    """Heat at the site: days a year whose maximum is above the brief's threshold, and degree-days above it.

    Modelled by CMIP6 climate models at about 27 km (median across models, with the
    2050 range). 'now' is the models' 1995-2014, not a measurement. Hot days raise
    evaporative and hybrid cooling's water use (see water_demand).
    """
    hazards = _site(tool_context)["hazards"]
    if hazards.get("heat_days_now") is None:
        return {"error": "This pack has no heat data", "note": hazards.get("heat_note")}
    return _remember(tool_context, "heat_days", {
        "threshold_c": hazards.get("heat_threshold_c"),
        "days_now": hazards.get("heat_days_now"),
        "days_2050": hazards.get("heat_days_2050"),
        "days_2050_range_across_models": hazards.get("heat_days_2050_range"),
        "degree_days_now": hazards.get("heat_degree_days_now"),
        "degree_days_2050": hazards.get("heat_degree_days_2050"),
        "scenario_2050": hazards.get("heat_scenario"),
        "source": "NASA/GDDP-CMIP6 (Earth Engine); median across the pack's climate models",
        "caveat": "Modelled climate at about 27 km; screening only.",
    })


@lru_cache
def _assumptions(region: str) -> dict:
    # The pack's own folder: git for Maharashtra, the local copy for a judge-built pack (app/packs.py).
    return yaml.safe_load((load_region(region)["dir"] / "assumptions.yaml").read_text(encoding="utf-8"))


def water_demand(tool_context: ToolContext) -> dict:
    """How much water this brief's data centre would need each day, computed from the brief's IT load and cooling.

    Litres a day = IT load (MW) x 24 h x 1,000 kWh/MWh x WUE (litres per kWh).
    When the brief says "compare", all three cooling approaches are returned. A
    factor marked verified: false is an assumption, and you must say so.
    """
    brief = tool_context.state["brief"]
    factors = _assumptions(tool_context.state["region"])
    mw = brief.get("capacity_mw")
    if not mw:
        return {"error": "The brief has no IT load (capacity_mw), so demand can't be computed"}
    cooling = brief.get("cooling") or "compare"
    approaches = ["evaporative", "hybrid", "closed_loop"] if cooling == "compare" else [cooling]
    kwh_per_day = mw * 24 * 1000
    hot = factors["hot_day_multiplier"]
    extra = factors["closed_loop_extra_energy"]
    result: dict[str, Any] = {"it_load_mw": mw, "approaches": {}}
    for name in approaches:
        wue = factors["wue_l_per_kwh"][name]
        typical = kwh_per_day * wue["value"] / 1e6
        entry = {
            "wue_l_per_kwh": wue["value"],
            "wue_verified": wue["verified"],
            "typical_day_mld": round(typical, 3),
            "hot_day_mld": round(typical * hot["value"], 3) if name != "closed_loop" else round(typical, 3),
            "hot_day_multiplier_verified": hot["verified"],
            "source": wue["source"],
        }
        if name == "closed_loop":
            entry["water_at_power_plants_mld"] = round(kwh_per_day * extra["extra_pue"] * extra["grid_water_l_per_kwh"] / 1e6, 3)
            entry["power_plant_note"] = (
                f"Dry cooling uses about {extra['extra_pue']} more kWh per kWh of IT energy; at "
                f"{extra['grid_water_l_per_kwh']} L/kWh at thermal plants that water is used off site. "
                "Extra-PUE figure unverified."
            )
        result["approaches"][name] = entry
        _remember(tool_context, f"water_demand.{name}", entry)
    hazards = _site(tool_context)["hazards"]
    hot_days = hazards.get("water_cooling_days_2050")
    if hot_days is not None:
        # A year in 2050: days above the cooling switch-over temperature at the hot-day rate, the rest at the
        # typical rate. Code does the sum.
        result["hot_days_2050"] = hot_days
        result["hot_day_means"] = f"daily maximum above {hazards.get('cooling_switch_over_c')} °C, when the plant cools with water (assumption, unverified)"
        for name, entry in result["approaches"].items():
            entry["year_2050_ml"] = round(entry["typical_day_mld"] * (365 - hot_days) + entry["hot_day_mld"] * hot_days, 1)
            _remember(tool_context, f"water_demand.{name}", entry)
    result["no_potable_water_for_cooling"] = brief.get("no_potable_water_for_cooling")
    result["water_source_in_brief"] = brief.get("water_source")
    return result


def water_balance(sources: list[dict], tool_context: ToolContext) -> dict:
    """Add up supply figures you read in passages and compare them with this brief's demand. Code does the sums.

    Args:
        sources: each {"source": name, "mld": million litres a day you read, "passage_id": where you read it}.
            Use only figures that appear in a passage you retrieved.
    """
    demand = water_demand(tool_context)
    if "error" in demand:
        return demand
    known = {p["passage_id"] for key, value in tool_context.state.to_dict().items() if key.startswith("passages_") for p in value or []}
    usable, rejected = [], []
    for entry in sources:
        mld = entry.get("mld")
        if not isinstance(mld, (int, float)) or entry.get("passage_id") not in known:
            rejected.append({**entry, "why": "no number, or the passage was never retrieved"})
        else:
            usable.append(entry)
    total = round(sum(e["mld"] for e in usable), 3)
    coverage = {}
    for name, approach in demand["approaches"].items():
        for day in ("typical_day_mld", "hot_day_mld"):
            need = approach[day]
            coverage[f"{name}.{day.removesuffix('_mld')}"] = None if not need else round(total / need, 2)
    return _remember(tool_context, "water_balance", {"documented_supply_mld": total, "coverage": coverage, "used": usable, "rejected": rejected})


def power(tool_context: ToolContext) -> dict:
    """Distance to the nearest 220 kV+ substation and how many are within 10 km. Spare capacity is never known."""
    p = _site(tool_context)["power"]
    nearest = p.get("nearest_ehv") or {}
    return _remember(tool_context, "power", {
        "nearest_ehv_km": p.get("nearest_ehv_km"),
        "nearest_ehv_name": nearest.get("name"),
        "nearest_ehv_kv": nearest.get("kv"),
        "ehv_within_10km": p.get("ehv_within_10km"),
        "ehv_400kv_within_10km": p.get("ehv_400kv_within_10km"),
        "grid_capacity": p.get("grid_capacity"),
        "note": "Two substations within 10 km make two feeds possible, never proven: they may share an upstream line.",
    })


def precedents_near(tool_context: ToolContext) -> dict:
    """Named company data-centre projects within 25 km: context only, never a finding about this site."""
    site = _site(tool_context)
    folder = load_region(tool_context.state["region"])["dir"]
    # A judge-built pack has only the collector's list (precedents are context, not approved at checkpoint B).
    path = folder / "precedents.csv" if (folder / "precedents.csv").exists() else folder / "precedents.draft.csv"
    if not path.exists():
        return {"precedents": [], "note": "No precedents recorded for this region"}
    near = []
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            km = _km(site["lat"], site["lon"], float(row["lat"]), float(row["lon"]))
            if km <= 25:
                near.append({"name": row["name"], "km": round(km, 1), "location_precision": row["precision"], "source_url": row["source_url"]})
    note = "Context only. Never use a precedent to say opposition here is weak or strong."
    if path.name == "precedents.draft.csv":
        note += " Found by the document collector, not reviewed."
    return {"precedents": sorted(near, key=lambda r: r["km"]), "note": note}


def _km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
