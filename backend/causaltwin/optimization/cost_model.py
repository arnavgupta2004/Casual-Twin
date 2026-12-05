"""Operator-supplied burden and an explicit, decomposable utility.

There are no default costs and no default economic weights. Without a valid
profile the engine produces risk-only rankings and reports
``cost_optimization_available = false``.

Utility (only when every weighted field is complete for every evaluated action):

    U(a) = w_risk * B(a) - sum_f w_f * c_f(a) / max_b c_f(b)

* ``B(a)`` is the conservative risk benefit used by the scenario mode (decision
  lower bound; min over scenarios; or the probability-weighted value), in
  absolute risk units.
* ``c_f(a)`` is the operator value of burden field ``f``; it is divided by the
  largest value of that field over the evaluated actions (a documented,
  unit-free scaling; ``max = 0`` gives 0). Fields of different units are never
  added except through the operator's weights.
* No intervention has ``B = 0`` and zero action burden by definition (it
  incurs none of the listed action costs; the consequences of *not* acting are
  represented only through risk).
"""

from __future__ import annotations

from typing import Any

from causaltwin.optimization.config import NO_INTERVENTION
from causaltwin.optimization.schemas import COST_FIELDS, CostProfile

NO_COST_NOTE = ("No operator cost profile was supplied: rankings are by risk reduction only. No monetary savings, "
                "downtime savings or cost-optimal decisions are claimed.")


def cost_availability(profile: CostProfile | None, actions: list[str]) -> dict[str, Any]:
    """What cost analyses the supplied profile supports for ``actions``."""
    if profile is None:
        return {"cost_profile_supplied": False, "cost_optimization_available": False, "pareto_available": False,
                "complete_fields": [], "reason": NO_COST_NOTE}
    complete = profile.complete_fields(actions)
    weights = profile.weights or {}
    weighted = [f for f in COST_FIELDS if weights.get(f, 0) > 0]
    missing_weighted = [f for f in weighted if f not in complete]
    if not profile.weights:
        reason = "cost profile has no explicit utility weights; only a Pareto analysis is possible"
        available = False
    elif not weighted:
        reason = "no burden field has a positive weight; utility would equal the risk term alone"
        available = False
    elif missing_weighted:
        reason = f"weighted fields {missing_weighted} lack values for some evaluated actions; utility disabled"
        available = False
    else:
        reason = "complete for every weighted field"
        available = True
    return {"cost_profile_supplied": True, "cost_optimization_available": available,
            "pareto_available": bool(complete), "complete_fields": complete, "weighted_fields": weighted,
            "reason": reason, "source": profile.source,
            "units": {f: profile.unit_of(f) for f in complete}}


def utility_table(profile: CostProfile, benefits: dict[str, float], actions: list[str]) -> list[dict[str, Any]]:
    """Utility of each action and of no intervention, with every term shown."""
    weights = profile.weights or {}
    fields = [f for f in COST_FIELDS if weights.get(f, 0) > 0]
    scale = {}
    for f in fields:
        vals = [getattr(profile.entry(a), f) for a in actions]
        scale[f] = max(vals) if vals else 0.0
    rows = []
    for a in [*actions, NO_INTERVENTION]:
        b = 0.0 if a == NO_INTERVENTION else benefits[a]
        terms = {"risk": weights["risk"] * b}
        raw = {}
        for f in fields:
            v = 0.0 if a == NO_INTERVENTION else float(getattr(profile.entry(a), f))
            raw[f] = v
            norm = 0.0 if scale[f] == 0 else v / scale[f]
            terms[f] = -weights[f] * norm
        rows.append({"action_id": a, "conservative_risk_benefit": b, "raw_burden": raw,
                     "normalisation_divisor": scale, "terms": terms, "utility": sum(terms.values())})
    return sorted(rows, key=lambda r: -r["utility"])
