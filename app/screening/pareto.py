"""Stage 2: drop only the sites another site beats on every measure. Code only.

No weights and no score (docs/project.md §4): measures with no common unit are never
added up. A site is dropped when another is at least as good on every measure
and strictly better on at least one. Everything else stays in the trade-off set.
"""

import math
from typing import Any

from app.models import MeasureSpec


def oriented(value: Any, measure: MeasureSpec) -> float:
    """Lower is always better after this; a missing value counts as the worst."""
    if value is None:
        return math.inf
    return float(value) if measure.better == "lower" else -float(value)


def dominates(a: dict, b: dict, measures: list[MeasureSpec]) -> bool:
    pairs = [(oriented(a[m.id], m), oriented(b[m.id], m)) for m in measures]
    return all(x <= y for x, y in pairs) and any(x < y for x, y in pairs)


def dominated_by(metrics: dict[str, dict], measures: list[MeasureSpec]) -> dict[str, list[str]]:
    """For every site, the sites that beat it on every measure (empty: it stays)."""
    ids = sorted(metrics)
    return {i: [j for j in ids if j != i and dominates(metrics[j], metrics[i], measures)] for i in ids}


def rank(ids: list[str], metrics: dict[str, dict], measures: list[MeasureSpec], priorities: list[str], tie_break) -> list[str]:
    """Order the trade-off set by the brief's priorities, treating differences within a tolerance as ties."""
    by_id = {m.id: m for m in measures}

    def key(site: str):
        parts = []
        for name in priorities:
            measure = by_id[name]
            value = oriented(metrics[site][name], measure)
            parts.append(math.floor(value / measure.tolerance) if measure.tolerance and math.isfinite(value) else value)
        return (*parts, *tie_break(site))

    return sorted(ids, key=key)
