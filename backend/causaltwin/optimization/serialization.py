"""Output files of the Phase 4 optimizer and flattening of decisions into tables."""

from __future__ import annotations

import json
from typing import Any

from causaltwin.estimation.serialization import (
    _clean,
    _default,
    model_specification_fingerprint,
    run_environment,
    write_csv,
    write_json,
)

REQUIRED_OUTPUTS: tuple[str, ...] = (
    "action_effects_confirmatory.csv",
    "action_effects_confirmatory_per_episode.csv",
    "action_reliability_diagnostics.csv",
    "action_rankings_by_scenario.csv",
    "robust_action_rankings.csv",
    "weighted_action_rankings.csv",
    "action_feasibility.csv",
    "model_alarm_warnings.csv",
    "pareto_front.csv",
    "recommendations.json",
    "recommendation_traces.json",
    "optimization_summary.json",
    "run_metadata.json",
)

CONFIRMATORY_COLUMNS = (
    "scenario", "action_id", "intervention_variable", "intervention_value", "evidence_stage", "seed", "n_episodes",
    "baseline_mean_risk", "intervened_mean_risk", "mean_risk_reduction", "se", "t_ci_low", "t_ci_high",
    "bootstrap_ci_low", "bootstrap_ci_high", "conservative_lower", "conservative_upper", "decision_lower",
    "decision_upper", "reliability", "effect_type",
)

__all__ = [
    "CONFIRMATORY_COLUMNS",
    "REQUIRED_OUTPUTS",
    "decision_ranking_rows",
    "decision_summary",
    "jsonable",
    "model_specification_fingerprint",
    "run_environment",
    "write_csv",
    "write_json",
]


def jsonable(obj: Any) -> Any:
    """Plain-JSON copy of a decision (numpy scalars converted, non-finite floats -> None)."""
    return _clean(json.loads(json.dumps(obj, default=_default)))


def decision_ranking_rows(decision: dict[str, Any], label: str) -> list[dict[str, Any]]:
    """One row per action (plus no intervention) for a decision."""
    rows = []
    sel = decision["selected_action"]
    for r in decision["ranking"]:
        rows.append({"request": label, "scenario_mode": decision["scenario_mode"],
                     "scenarios": ";".join(decision["scenarios"]), "rank": r["rank"], "action_id": r["action_id"],
                     "status": r["status"], "objective_name": decision["objective_name"], "objective": r["objective"],
                     "point_estimate": r["point_estimate"], "worst_case_scenario": r["worst_case_scenario"],
                     "harmful_scenarios": ";".join(r["harmful_scenarios"]),
                     "possibly_harmful_scenarios": ";".join(r["possibly_harmful_scenarios"]),
                     "non_positive_scenarios": ";".join(f"{k}:{v}" for k, v in r["non_positive_scenarios"].items()),
                     "selected": r["action_id"] == sel, "decision": decision["decision"]})
    rows.append({"request": label, "scenario_mode": decision["scenario_mode"],
                 "scenarios": ";".join(decision["scenarios"]), "rank": None, "action_id": "NO_INTERVENTION",
                 "status": "BASELINE_OPTION", "objective_name": decision["objective_name"], "objective": 0.0,
                 "point_estimate": 0.0, "worst_case_scenario": None, "harmful_scenarios": "",
                 "possibly_harmful_scenarios": "", "non_positive_scenarios": "",
                 "selected": sel == "NO_INTERVENTION", "decision": decision["decision"]})
    return rows


def decision_summary(decision: dict[str, Any], label: str) -> dict[str, Any]:
    keys = ("decision", "selected_action", "scenario_mode", "scenarios", "scenario_probabilities",
            "probability_source", "objective_name", "estimated_risk_reduction", "conservative_lower_bound",
            "conservative_upper_bound", "decision_lower_bound", "bounds_refer_to_scenario", "n_episodes",
            "uncertainty_reliability", "cost_optimization_available", "hard_constraints_satisfied",
            "abstention_reason", "validity_warning")
    out = {"request": label, **{k: decision.get(k) for k in keys}}
    out["model_warning_codes"] = sorted({w["code"] for w in decision["model_warnings"]})
    return out
