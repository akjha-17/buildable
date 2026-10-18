"""The deterministic funnel: brief in, every candidate's fate out. Code only, no model, no network.

    find candidates   parcels touching the brief's circle, big enough
    stage 1 rules     every rule checked for every candidate (D8); any failure excludes
    stage 2 measures  drop the sites another site beats on every measure
    rank and cut      order the rest by the brief's priorities; the top N go to the agents (D7)

The same brief and the same pack always give the same result. That is tested.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.models import Brief, SiteRecord
from app.regions import Pack
from app.screening import pareto, rules
from onboarding import geo

ESTATE_WORDS = re.compile(r"\b(MIDC|industrial|estate|area|park|zone|SEZ|cluster)\b", re.IGNORECASE)


class BriefIncomplete(ValueError):
    pass


@dataclass
class FunnelResult:
    sites: list[SiteRecord]
    counts: dict
    excluded_by: dict[str, int]
    priorities: list[str]
    params: dict = field(default_factory=dict)


def run_funnel(brief: Brief, pack: Pack) -> FunnelResult:
    from shapely.geometry import Point

    if brief.anchor is None or brief.anchor.lat is None or brief.max_distance_km is None:
        raise BriefIncomplete("The brief needs a place and a search radius")
    priorities = brief.priorities or pack.rules.default_priorities
    measure_ids = {m.id for m in pack.rules.measures}
    unknown = [p for p in priorities if p not in measure_ids]
    if unknown:
        raise BriefIncomplete(f"Unknown priorities {unknown}; choose from {sorted(measure_ids)}")
    # Measures named in the priorities come first, the rest after, so ranking always uses all of them.
    order = list(priorities) + [m.id for m in pack.rules.measures if m.id not in priorities]

    # 1. Candidates: parcels touching the circle, at least the land the brief needs.
    anchor = geo.to_metres(Point(brief.anchor.lon, brief.anchor.lat), pack.crs_m)
    circle = anchor.buffer(brief.max_distance_km * 1000)
    min_area = brief.min_area_ha or 0
    candidates = []
    for i in (pack.index.query(circle, predicate="intersects") if pack.index else []):
        parcel = pack.parcels[int(i)]
        if parcel["properties"]["area_ha"] >= min_area and parcel["id"] in pack.facts:
            candidates.append((parcel, round(parcel["geometry_m"].distance(anchor) / 1000, 2)))
    # Short ids for people, nearest first; the parcel id breaks ties so numbering never wobbles.
    candidates.sort(key=lambda c: (c[1], c[0]["id"]))

    # 2. Every rule, for every candidate.
    scenario = pack.assumptions.get("heat_scenario") or rules.DEFAULT_HEAT_SCENARIO
    evaluated = []
    for n, (parcel, distance) in enumerate(candidates, start=1):
        facts = pack.facts[parcel["id"]]
        named = rules.values(facts, brief.heat_threshold_c, scenario)
        checks = [c for c in (rules.check(r, named, brief) for r in pack.rules.rules) if c]
        evaluated.append({
            "site_id": f"S-{n:02d}",
            "parcel": parcel,
            "distance": distance,
            "facts": facts,
            "named": named,
            "checks": checks,
            "passed": all(c.passed is not False for c in checks),
            "flags": rules.flags(pack.rules.flags, named, facts, brief),
            "metrics": {m.id: named.get(m.fact) for m in pack.rules.measures},
            "heat": rules.heat_at(facts, brief.heat_threshold_c, scenario),
        })

    # 3. Measurements: the front is everyone no other survivor beats on every measure.
    survivors = {e["site_id"]: e for e in evaluated if e["passed"]}
    beaten = pareto.dominated_by({k: e["metrics"] for k, e in survivors.items()}, pack.rules.measures)
    front = [k for k, by in beaten.items() if not by]

    # 4. Rank the front by the brief's priorities. The trade-off set is its top N (the review budget), and every site in
    #    it gets the AI review (team's request, 18 Oct): none is left "not reviewed". The rest of the front is kept as
    #    ranked lower, with its rank.
    ranked = pareto.rank(
        front,
        {k: survivors[k]["metrics"] for k in front},
        pack.rules.measures,
        order,
        tie_break=lambda k: (-survivors[k]["parcel"]["properties"]["area_ha"], k),
    )
    rank_of = {k: i + 1 for i, k in enumerate(ranked)}
    tradeoff = ranked[: brief.review_budget]
    shortlist = set(tradeoff)
    outranked = set(ranked[brief.review_budget:])

    computed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    sites = []
    for e in evaluated:
        k = e["site_id"]
        if not e["passed"]:
            state = "excluded"
        elif beaten.get(k) or k in outranked:
            state = "dropped"
        else:
            state = "shortlist"
        sites.append(_record(e, state, rank_of.get(k), beaten.get(k, []), brief, pack, computed_at, outranked=k in outranked))

    excluded_by = {r.id: 0 for r in pack.rules.rules}
    for e in evaluated:
        for c in e["checks"]:
            if c.passed is False:
                excluded_by[c.rule] += 1
    counts = {
        "candidates": len(sites),
        "passed_rules": len(survivors),
        "excluded": len(sites) - len(survivors),
        "dropped": sum(1 for s in sites if s.funnel_state == "dropped"),
        "outranked": len(outranked),
        "tradeoff": len(tradeoff),
        "shortlist": len(shortlist),
    }
    params = {
        "anchor": brief.anchor.model_dump(),
        "max_distance_km": brief.max_distance_km,
        "min_area_ha": min_area,
        "review_budget": brief.review_budget,
        "max_grid_distance_km": brief.max_grid_distance_km,
    }
    return FunnelResult(sites, counts, excluded_by, order, params)


def _water_cooling_days(facts: dict, pack: Pack, scenario: str) -> dict:
    """Days a year above the cooling plant's switch-over temperature: when evaporative and hybrid plants use water."""
    switch = (pack.assumptions.get("cooling_switch_over_c") or {}).get("value")
    if switch is None:
        return {}
    at = rules.heat_at(facts, switch, scenario)
    return {
        "cooling_switch_over_c": at.get("threshold_c"),
        "water_cooling_days_now": at.get("days_now"),
        "water_cooling_days_2050": at.get("days_2050"),
    }


def _name(props: dict, region_label: str) -> str:
    # OpenStreetMap often names a plot after the company on it; a candidate is the land, not the company.
    estate = props.get("estate")
    if estate and ESTATE_WORDS.search(estate):
        return estate
    return f"Industrial land, {props.get('district') or region_label}"


def _record(e: dict, state: str, rank: int | None, dominated: list[str], brief: Brief, pack: Pack, computed_at: str,
            outranked: bool = False) -> SiteRecord:
    props = e["parcel"]["properties"]
    facts, named, heat = e["facts"], e["named"], e["heat"]
    protected = facts["protected_areas"]
    grid = facts["grid"]
    water = facts["water"]
    return SiteRecord(
        id=e["site_id"],
        parcel_id=e["parcel"]["id"],
        name=_name(props, pack.config.get("label", pack.name)),
        mapped_as=props.get("estate"),
        lat=props["lat"],
        lon=props["lon"],
        source=props["source_url"],
        area_ha=props["area_ha"],
        district=props.get("district"),
        estate=props.get("estate"),
        distance_km=e["distance"],
        funnel_state=state,
        rank=rank,
        exclusions={
            "passed": e["passed"],
            "protected_area": {
                "inside": named["protected_area_share"] > 0,
                "nearest_km": named["protected_area_km"],
                "name": (protected.get("nearest") or {}).get("name"),
            },
            "checks": [c.model_dump() for c in e["checks"]],
        },
        water={
            "baseline_stress": named["water_today"],
            "projected_2050": named["water_2050"],
            "label_today": (water.get("baseline") or {}).get("label"),
            "label_2050": (water.get("y2050") or {}).get("label"),
            "basin": (water.get("baseline") or {}).get("basin"),
            "scale_caveat": "basin-level; screening only",
        },
        hazards={
            "flood_history": (named["flood_events"] or 0) > 0,
            "flood_events": named["flood_events"],
            "flooded_share": facts["floods"].get("flooded_share"),
            "heat_days_now": heat.get("days_now"),
            "heat_days_2050": heat.get("days_2050"),
            "heat_days_2050_range": heat.get("days_2050_range"),
            "heat_degree_days_now": heat.get("dd_now"),
            "heat_degree_days_2050": heat.get("dd_2050"),
            "heat_threshold_c": heat.get("threshold_c", brief.heat_threshold_c),
            "heat_scenario": heat.get("scenario"),
            **_water_cooling_days(facts, pack, pack.assumptions.get("heat_scenario") or rules.DEFAULT_HEAT_SCENARIO),
            "heat_note": (
                "Modelled: median of the pack's CMIP6 models; 'now' is their 1995-2014. Days a year with a daily "
                "maximum above the threshold, and degree-days above it." if heat else "Heat is not computed in this pack."
            ),
            "cyclone_tracks_nearby": None,
        },
        power={
            "nearest_ehv_km": named["grid_km"],
            "nearest_ehv": grid.get("nearest"),
            "ehv_within_10km": named["substations_10km"],
            "ehv_400kv_within_10km": grid.get("within_10km_400kv"),
            "planned_ehv_by_online_year": None,
            "grid_capacity": f"unconfirmed — confirm with {pack.config.get('transmission_utility') or 'the transmission utility'}",
        },
        flags=e["flags"],
        facts={"seismic_zone": None, "cable_landing_km": None, "nearby_generation_mw": None},
        resilience={
            "metrics": e["metrics"],
            "dominated_by": dominated,
            "outranked": outranked,  # unbeaten, but below the top N by the brief's priorities
            "scenario": {"cooling": brief.cooling, "water_source": brief.water_source},
        },
        provenance={
            "computed_at": computed_at,
            "pack": {"name": pack.name, "version": pack.config.get("version"), "status": pack.config.get("status")},
            "datasets": pack.facts_meta.get("provenance", {}),
            "synthetic": False,
        },
    )
