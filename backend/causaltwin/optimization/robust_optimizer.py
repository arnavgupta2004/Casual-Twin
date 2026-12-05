"""Objectives over the finite action set, for the three scenario modes.

Let ``ARR(a, s)`` be the risk reduction of action ``a`` in scenario ``s`` and
``LCB(a, s)`` its decision lower bound.

* **known** ``s``:   ``a* = argmax_a LCB(a, s)``
* **robust** ``S``:  ``a* = argmax_a min_{s in S} LCB(a, s)`` (maximin; a harmful
  scenario is never averaged away)
* **weighted** ``p``: ``a* = argmax_a sum_s p_s LCB(a, s)``, reported with
  ``sum_s p_s ARR(a, s)`` and the worst scenario; any confidently harmful
  scenario with ``p_s > 0`` rejects the action.

Only actions whose aggregated status is RECOMMENDED or CONDITIONAL_RECOMMENDATION
are eligible to be selected. The optimum is over the seven tested templates
plus no intervention; it is not a global optimum.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from causaltwin.optimization.scenario_policy import (
    CONDITIONAL,
    INSUFFICIENT_EVIDENCE,
    NEGLIGIBLE_BENEFIT,
    NO_BENEFIT,
    POSITIVE,
    POSSIBLE_BENEFIT,
    RECOMMENDED,
    REJECTED_CONSTRAINT,
    REJECTED_HARMFUL,
    CellAssessment,
    worst_status,
)


@dataclass
class ActionAggregate:
    """One action's standing under the requested scenario mode."""

    action_id: str
    mode: str
    status: str
    objective: float                 # the quantity the optimiser maximises
    objective_name: str
    point_estimate: float            # known: ARR; robust: min ARR; weighted: expected ARR
    worst_case_scenario: str
    worst_case_mean: float
    worst_case_decision_lower: float
    worst_case_conservative_lower: float
    helps_all_scenarios: bool
    harmful_scenarios: list[str]          # confidently harmful (REJECTED_HARMFUL)
    possibly_harmful_scenarios: list[str]  # negative point estimate
    non_positive_scenarios: dict[str, str]  # scenario -> status, where the action is not RECOMMENDED/CONDITIONAL
    cells: list[CellAssessment] = field(default_factory=list)
    expected_mean: float | None = None
    expected_decision_lower: float | None = None
    weights: dict[str, float] | None = None

    def as_dict(self) -> dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items() if k != "cells"}
        d["per_scenario"] = [c.as_dict() for c in self.cells]
        return d


def _common(action_id: str, cells: list[CellAssessment]) -> dict[str, Any]:
    worst = min(cells, key=lambda c: (c.decision_lower, c.mean))
    return {
        "worst_case_scenario": worst.scenario, "worst_case_mean": worst.mean,
        "worst_case_decision_lower": worst.decision_lower, "worst_case_conservative_lower": worst.conservative_lower,
        "helps_all_scenarios": all(c.status in POSITIVE for c in cells),
        "harmful_scenarios": [c.scenario for c in cells if c.status == REJECTED_HARMFUL],
        "possibly_harmful_scenarios": [c.scenario for c in cells if c.possibly_harmful],
        "non_positive_scenarios": {c.scenario: c.status for c in cells if c.status not in POSITIVE},
        "cells": cells,
    }


def aggregate_known(cell: CellAssessment) -> ActionAggregate:
    return ActionAggregate(cell.action_id, "known", cell.status, cell.decision_lower, "decision_lower_bound",
                           cell.mean, **_common(cell.action_id, [cell]))


def aggregate_robust(action_id: str, cells: list[CellAssessment]) -> ActionAggregate:
    """Maximin standing.

    Robustly beneficial = the decision lower bound is positive in *every* listed
    scenario (each cell RECOMMENDED, CONDITIONAL or NEGLIGIBLE_BENEFIT) and the
    benefit is material in at least one. It is RECOMMENDED only if every cell is
    RECOMMENDED; a cell that is merely negligible downgrades it to CONDITIONAL.
    Otherwise the robust status is the worst per-scenario status.
    """
    statuses = [c.status for c in cells]
    if all(s in (*POSITIVE, NEGLIGIBLE_BENEFIT) for s in statuses) and any(s in POSITIVE for s in statuses):
        status = RECOMMENDED if all(s == RECOMMENDED for s in statuses) else CONDITIONAL
    else:
        status = worst_status(statuses)
    return ActionAggregate(action_id, "robust", status, min(c.decision_lower for c in cells),
                           "min_over_scenarios_decision_lower_bound", min(c.mean for c in cells),
                           **_common(action_id, cells))


def aggregate_weighted(action_id: str, cells: list[CellAssessment], weights: dict[str, float],
                       materiality: float) -> ActionAggregate:
    """Probability-weighted standing; harm or a hard-limit violation in any p > 0 scenario is never hidden."""
    live = [c for c in cells if weights[c.scenario] > 0]
    exp_mean = sum(weights[c.scenario] * c.mean for c in live)
    exp_lo = sum(weights[c.scenario] * c.decision_lower for c in live)
    statuses = [c.status for c in live]
    if REJECTED_CONSTRAINT in statuses:
        status = REJECTED_CONSTRAINT
    elif REJECTED_HARMFUL in statuses:
        status = REJECTED_HARMFUL
    elif INSUFFICIENT_EVIDENCE in statuses:
        status = INSUFFICIENT_EVIDENCE
    elif exp_lo <= 0:
        status = POSSIBLE_BENEFIT if exp_mean > 0 else NO_BENEFIT
    elif exp_mean < materiality:
        status = NEGLIGIBLE_BENEFIT
    elif len(live) == 1 and statuses[0] == RECOMMENDED:
        status = RECOMMENDED
    else:
        status = CONDITIONAL  # scenario uncertainty remains by construction
    agg = ActionAggregate(action_id, "weighted", status, exp_lo, "expected_decision_lower_bound", exp_mean,
                          **_common(action_id, live), expected_mean=exp_mean, expected_decision_lower=exp_lo,
                          weights=dict(weights))
    return agg


def rank(aggregates: list[ActionAggregate]) -> list[ActionAggregate]:
    """Eligible actions first, by objective (desc), then point estimate (desc); then the rest likewise."""
    return sorted(aggregates, key=lambda a: (a.status not in POSITIVE, -a.objective, -a.point_estimate))


def select(aggregates: list[ActionAggregate]) -> ActionAggregate | None:
    """Best eligible action, or ``None`` if no action is RECOMMENDED/CONDITIONAL."""
    eligible = [a for a in rank(aggregates) if a.status in POSITIVE]
    return eligible[0] if eligible else None


ABSTAIN_REASONS = (POSSIBLE_BENEFIT, INSUFFICIENT_EVIDENCE)


def no_selection_decision(aggregates: list[ActionAggregate]) -> str:
    """ABSTAIN if more evidence could change the answer, else NO_ACTION_SUPPORTED."""
    if any(a.status in ABSTAIN_REASONS for a in aggregates):
        return "ABSTAIN"
    return "NO_ACTION_SUPPORTED"
