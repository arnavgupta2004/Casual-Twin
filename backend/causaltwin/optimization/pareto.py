"""Risk-benefit versus operator burden Pareto frontier.

Objectives: maximise conservative risk benefit; minimise each complete burden
field. ``a`` dominates ``b`` if ``a`` is at least as good on every objective
and strictly better on at least one. Only actions that satisfy every
configured hard limit are compared; no intervention (benefit 0, burden 0) is
always included.
"""

from __future__ import annotations

from typing import Any

from causaltwin.optimization.config import NO_INTERVENTION
from causaltwin.optimization.schemas import CostProfile

PARETO_UNAVAILABLE_NOTE = ("Pareto analysis unavailable: no operator burden data with declared units was supplied "
                           "for every evaluated action. Only risk-effect rankings are shown.")


def dominates(a: dict[str, float], b: dict[str, float], benefit_key: str, burden_keys: list[str]) -> bool:
    ge = a[benefit_key] >= b[benefit_key] and all(a[k] <= b[k] for k in burden_keys)
    gt = a[benefit_key] > b[benefit_key] or any(a[k] < b[k] for k in burden_keys)
    return ge and gt


def pareto_front(points: list[dict[str, Any]], benefit_key: str, burden_keys: list[str]) -> list[dict[str, Any]]:
    """Mark each point ``pareto_optimal`` and list who dominates it."""
    out = []
    for p in points:
        by = [q["action_id"] for q in points if q is not p and dominates(q, p, benefit_key, burden_keys)]
        out.append({**p, "pareto_optimal": not by, "dominated_by": by})
    return out


def pareto_analysis(profile: CostProfile | None, benefits: dict[str, float], feasible: list[str],
                    complete_fields: list[str], context: dict[str, Any]) -> dict[str, Any]:
    if profile is None or not complete_fields:
        return {"available": False, "note": PARETO_UNAVAILABLE_NOTE, "points": []}
    pts = [{"action_id": a, "conservative_risk_benefit": benefits[a],
            **{f: float(getattr(profile.entry(a), f)) for f in complete_fields}} for a in feasible]
    pts.append({"action_id": NO_INTERVENTION, "conservative_risk_benefit": 0.0, **{f: 0.0 for f in complete_fields}})
    front = pareto_front(pts, "conservative_risk_benefit", complete_fields)
    return {"available": True, "objectives": {"maximise": "conservative_risk_benefit", "minimise": complete_fields},
            "units": {f: profile.unit_of(f) for f in complete_fields}, "cost_source": profile.source,
            "context": context, "points": front,
            "pareto_optimal": [p["action_id"] for p in front if p["pareto_optimal"]],
            "dominated": [p["action_id"] for p in front if not p["pareto_optimal"]]}
