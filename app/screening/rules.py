"""Stage 1 and the flags: a parcel's raw facts against rules.yaml. Code only, no model calls.

The pack holds raw facts (parcel_facts.json); this file is the one place that
turns them into the names rules.yaml uses, then applies the thresholds. A fact
that is missing makes a check "unknown", never a pass or a fail by guesswork.
"""

from typing import Any

from app.models import Brief, Check, Condition, Flag, FlagSpec, RuleSpec

ESA = "Eco Sensitive Area"
DEFAULT_HEAT_SCENARIO = "ssp245"  # when assumptions.yaml names none (heat_scenario): the nearer match to ssp370 by 2050


def heat_at(facts: dict, threshold_c: float, scenario: str) -> dict[str, Any]:
    """Heat at the computed threshold nearest the brief's: days and degree-days a year, today and 2050.

    Medians across the climate models, with the 2050 range (min to max). Empty
    when the pack has no heat.
    """
    heat = facts.get("heat")
    if not heat or "now" not in heat:
        return {}
    computed = sorted({float(band.split("_", 1)[1].replace("p", ".")) for band in heat["now"]})
    t = min(computed, key=lambda c: abs(c - threshold_c))
    tag = f"{t:g}".replace(".", "p")
    future = heat.get(scenario) or {}

    def get(period: dict, metric: str, stat: str = "median"):
        return ((period or {}).get(f"{metric}_{tag}") or {}).get(stat)

    return {
        "threshold_c": t,
        "scenario": scenario if future else None,
        "days_now": get(heat["now"], "days"),
        "days_2050": get(future, "days"),
        "days_2050_range": [get(future, "days", "min"), get(future, "days", "max")] if future else None,
        "dd_now": get(heat["now"], "dd"),
        "dd_2050": get(future, "dd"),
        "dd_2050_range": [get(future, "dd", "min"), get(future, "dd", "max")] if future else None,
    }


def values(facts: dict, heat_threshold_c: float = 32, heat_scenario: str = DEFAULT_HEAT_SCENARIO) -> dict[str, Any]:
    """The named values rules.yaml refers to, read from one parcel's facts."""
    protected = facts.get("protected_areas") or {}
    zones = facts.get("eco_sensitive_zones") or {}
    grid = facts.get("grid") or {}
    water = facts.get("water") or {}
    land = facts.get("land_cover") or {}
    floods = facts.get("floods") or {}
    forest = facts.get("forest_land") or {}
    return {
        "protected_area_share": min(1.0, sum(a["share"] for a in protected.get("inside", []))),
        "protected_area_km": (protected.get("nearest") or {}).get("km"),
        "zone_share": min(1.0, sum(z["share"] for z in zones.get("inside", []))),
        "mangrove_within_50m": land.get("mangrove_within_buffer"),
        "flood_events": floods.get("flood_events_max"),
        "grid_km": (grid.get("nearest") or {}).get("km"),
        "substations_10km": grid.get("within_10km"),
        "water_today": (water.get("baseline") or {}).get("value"),
        "water_2050": (water.get("y2050") or {}).get("value"),
        "forest_land_share": forest.get("share"),
        "tree_share": land.get("tree_share"),
        "eco_sensitive_areas": [a["name"] for a in facts.get("wdpa_other", []) if a.get("designation") == ESA],
        **{f"heat_{k}": v for k, v in heat_at(facts, heat_threshold_c, heat_scenario).items()
           if k in ("days_now", "days_2050", "dd_now", "dd_2050")},
    }


def threshold(condition: Condition, brief: Brief) -> Any:
    """The number a condition compares with; "brief.x" reads the brief."""
    (_, limit), = condition.items()
    if isinstance(limit, str) and limit.startswith("brief."):
        return getattr(brief, limit.removeprefix("brief."))
    return limit


def holds(condition: Condition, value: Any, brief: Brief) -> bool | None:
    """Whether the condition holds; None when the value (or the brief's threshold) is unknown."""
    (op, _), = condition.items()
    limit = threshold(condition, brief)
    if op == "not_empty":
        return bool(value) == bool(limit)
    if value is None or limit is None:
        return None
    if op == "above":
        return value > limit
    if op == "at_least":
        return value >= limit
    if op == "at_most":
        return value <= limit
    if op == "is":
        return bool(value) is bool(limit)
    raise ValueError(f"Unknown condition '{op}' in rules.yaml")


UNITS = {"protected_area_share": "share", "zone_share": "share", "flood_events": "events", "grid_km": "km"}


def check(rule: RuleSpec, named: dict, brief: Brief) -> Check | None:
    """One rule's result for one parcel; None when the rule applies only if the brief sets it and it doesn't."""
    if rule.only_if_brief_sets and getattr(brief, rule.only_if_brief_sets) is None:
        return None
    value = named.get(rule.fact)
    excluded = holds(rule.excludes_if, value, brief)
    return Check(
        rule=rule.id,
        label=rule.label,
        passed=None if excluded is None else not excluded,
        value=value,
        unit=UNITS.get(rule.fact),
        threshold=threshold(rule.excludes_if, brief),
    )


def flags(specs: list[FlagSpec], named: dict, facts: dict, brief: Brief) -> list[Flag]:
    raised = []
    for spec in specs:
        value = named.get(spec.fact)
        if holds(spec.when, value, brief):
            raised.append(Flag(id=spec.id, label=spec.label, value=value, detail=_detail(spec.id, facts, named), source=spec.source))
    return raised


def _detail(flag: str, facts: dict, named: dict) -> list[str]:
    """The names behind a flag, so the dossier and the policy agent can say which area it is."""
    if flag == "forest_land":
        return [f"{a['name']} ({a['designation']}, {a['share']:.0%} of the parcel)" for a in facts["forest_land"]["areas"]]
    if flag == "eco_sensitive_area":
        return [name + (" (draft; its village list decides)" if "western ghats" in name.lower() else "") for name in named["eco_sensitive_areas"]]
    if flag == "near_protected_area":
        nearest = facts["protected_areas"]["nearest"]
        return [f"{nearest['name']}, {nearest['km']} km"]
    return []
