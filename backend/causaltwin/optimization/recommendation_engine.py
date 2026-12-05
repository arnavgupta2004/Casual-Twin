"""The decision engine: evidence package + operator request -> decision with a full trace.

Pure function of its inputs (no simulation, no randomness), so the API can call
it per request on a saved, validated package.
"""

from __future__ import annotations

from typing import Any

from causaltwin.estimation.action_catalog import ACTION_INDEX
from causaltwin.optimization.config import (
    ACTION_IDS,
    NO_INTERVENTION,
    SEARCH_SCOPE_STATEMENT,
    VALIDITY_STATEMENT,
    DecisionPolicy,
)
from causaltwin.optimization.cost_model import cost_availability, utility_table
from causaltwin.optimization.evidence_loader import EvidenceError, OptimizationPackage
from causaltwin.optimization.explanation import build_trace
from causaltwin.optimization.pareto import pareto_analysis
from causaltwin.optimization.risk_constraints import (
    baseline_limit_status,
    hard_limit_status,
    model_alarm_warnings,
)
from causaltwin.optimization.robust_optimizer import (
    ActionAggregate,
    aggregate_known,
    aggregate_robust,
    aggregate_weighted,
    no_selection_decision,
    rank,
    select,
)
from causaltwin.optimization.scenario_policy import (
    BASELINE,
    POSITIVE,
    REJECTED_CONSTRAINT,
    STATUS_RULES,
    classify_cell,
)
from causaltwin.optimization.schemas import DecisionRequest
from causaltwin.optimization.uncertainty_policy import (
    ENVELOPE_NOTE,
    EpisodeDiagnostics,
    decision_bounds,
)


def policy_from_package(pkg: OptimizationPackage) -> DecisionPolicy:
    p = (pkg.metadata.get("optimization_configuration") or {}).get("decision_policy") or {}
    return DecisionPolicy(**p) if p else DecisionPolicy()


def _with_policy_bounds(row: Any, policy: DecisionPolicy) -> Any:
    """Recompute decision bounds from the envelope under ``policy`` (so a request can tighten the policy)."""
    diag = EpisodeDiagnostics(
        n=int(row["n_episodes"]), mean=float(row["mean_risk_reduction"]), sd=float(row["sd"]), se=float(row["se"]),
        skewness=0.0, excess_kurtosis=0.0, zero_fraction=0.0, median=0.0, mad=0.0, t_ci_low=0.0, t_ci_high=0.0,
        bootstrap_ci_low=0.0, bootstrap_ci_high=0.0, conservative_lower=float(row["conservative_lower"]),
        conservative_upper=float(row["conservative_upper"]), t_bootstrap_disagreement_se=0.0)
    lo, hi = decision_bounds(diag, str(row["reliability"]), policy)
    out = row.copy()
    out["decision_lower"], out["decision_upper"] = lo, hi
    return out


def _alternative(a: ActionAggregate) -> dict[str, Any]:
    return {"action_id": a.action_id, "status": a.status, "objective": a.objective,
            "point_estimate": a.point_estimate, "worst_case_scenario": a.worst_case_scenario,
            "harmful_scenarios": a.harmful_scenarios, "possibly_harmful_scenarios": a.possibly_harmful_scenarios,
            "non_positive_scenarios": a.non_positive_scenarios, "rule": STATUS_RULES.get(a.status, "")}


def recommend(pkg: OptimizationPackage, request: DecisionRequest, policy: DecisionPolicy | None = None) -> dict[str, Any]:
    """Decide for ``request`` from the evidence in ``pkg``."""
    policy = policy or policy_from_package(pkg)
    spec = request.scenario
    missing = [s for s in spec.scenarios if s not in pkg.scenarios]
    if missing:
        raise EvidenceError(f"the evidence package has no results for scenarios {missing}")
    actions = [a for a in ACTION_IDS if a not in request.excluded_actions]
    if not actions:
        raise EvidenceError("every action was excluded")

    # 1. per-cell status (hard limits first), 2. aggregation for the scenario mode
    cells: dict[str, list] = {a: [] for a in actions}
    limits: dict[str, dict[str, Any]] = {}
    for s in spec.scenarios:
        for a in actions:
            row = _with_policy_bounds(pkg.row(s, a), policy)
            hl = hard_limit_status(pkg.variable_effects, s, a, request.hard_limits)
            limits[f"{s}|{a}"] = hl
            cells[a].append(classify_cell(row, policy, hl["hard_constraints_satisfied"]))
    if spec.mode == "known":
        aggs = [aggregate_known(cells[a][0]) for a in actions]
    elif spec.mode == "robust":
        aggs = [aggregate_robust(a, cells[a]) for a in actions]
    else:
        aggs = [aggregate_weighted(a, cells[a], spec.probabilities or {}, policy.materiality_risk_reduction)
                for a in actions]
    ranked = rank(aggs)
    risk_choice = select(aggs)

    # 3. costs and Pareto (only with operator data)
    feasible = [a.action_id for a in aggs if a.status != REJECTED_CONSTRAINT]
    benefits = {a.action_id: a.objective for a in aggs}
    cost = cost_availability(request.cost_profile, actions)
    utility = None
    choice = risk_choice
    if cost["cost_optimization_available"] and request.cost_profile is not None:
        eligible = [a.action_id for a in aggs if a.status in POSITIVE]
        utility = utility_table(request.cost_profile, benefits, eligible) if eligible else []
        best = utility[0]["action_id"] if utility else NO_INTERVENTION
        choice = None if best == NO_INTERVENTION else next(a for a in aggs if a.action_id == best)
    pareto = pareto_analysis(request.cost_profile, benefits, feasible, cost["complete_fields"],
                             {"scenario_mode": spec.mode, "scenarios": list(spec.scenarios),
                              "benefit": aggs[0].objective_name})

    # 4. warnings and baseline
    vfx = pkg.variable_effects
    vfx = vfx[vfx["scenario"].isin(spec.scenarios) & vfx["action_id"].isin(actions)]
    warnings = model_alarm_warnings(vfx)
    baseline = {s: {"baseline_mean_risk": float(pkg.diagnostics[pkg.diagnostics["scenario"] == s]
                                                ["baseline_mean_risk"].mean()),
                    "hard_limits": baseline_limit_status(pkg.variable_effects, s, request.hard_limits)}
                for s in spec.scenarios}

    # 5. decision
    if choice is not None:
        decision = choice.status
        selected = choice.action_id
        reason = ""
    else:
        decision = no_selection_decision(aggs) if risk_choice is None else "NO_ACTION_SUPPORTED"
        selected = NO_INTERVENTION if decision == "NO_ACTION_SUPPORTED" else None
        if risk_choice is not None:
            reason = "Under the operator's utility weights no eligible action beats no intervention."
        elif decision == "ABSTAIN":
            reason = ("At least one action shows a possible benefit or lacks sufficient evidence; more evidence "
                      "could change the answer. Continuing without a tested action is the status quo, not a "
                      "recommendation.")
        else:
            reason = "Every tested action is harmful, non-beneficial, negligible or constraint-violating here."
        if spec.mode == "robust":
            conflicts = {a.action_id: a.non_positive_scenarios for a in ranked[:3]}
            reason += f" Scenario conflicts for the best-ranked actions: {conflicts}."
            safe = [a.action_id for a in aggs if a.objective > 0]
            if safe:
                reason += f" Positive in every scenario but not material in the worst case: {safe}."

    agg_sel = choice.as_dict() if choice is not None else None
    sel_warnings = warnings[warnings["action_id"] == selected] if selected else warnings.iloc[0:0]
    ev = []
    if choice is not None:
        sup = pkg.supporting.get(selected, {})
        for c in choice.cells:
            ev.append({**c.as_dict(), "evidence_type": "ACTION_LEVEL_RISK_REDUCTION_EVIDENCE (primary)",
                       "intervention": f"do({ACTION_INDEX[selected].variable} = {ACTION_INDEX[selected].value}) "
                                       f"from step 360 to episode end",
                       "phase3_exploratory_estimate": (sup.get("phase3_exploratory_estimates") or {}).get(c.scenario),
                       "hard_limit_check": limits[f"{c.scenario}|{selected}"]})
        ev.append({"evidence_type": "SUPPLEMENTARY (observational discovery and pulse interventions)",
                   **{k: v for k, v in sup.items() if k != "phase3_exploratory_estimates"}})

    top = agg_sel or {}
    worst = None
    if choice is not None:
        worst = min(choice.cells, key=lambda c: c.decision_lower)
    d: dict[str, Any] = {
        "decision": decision,
        "selected_action": selected,
        "scenario_mode": spec.mode,
        "scenario": spec.scenarios[0] if spec.mode == "known" else None,
        "scenarios": list(spec.scenarios),
        "scenario_probabilities": spec.probabilities,
        "probability_source": spec.probability_source,
        "objective_name": aggs[0].objective_name,
        "estimated_risk_reduction": top.get("point_estimate"),
        "conservative_lower_bound": worst.conservative_lower if worst else None,
        "conservative_upper_bound": worst.conservative_upper if worst else None,
        "decision_lower_bound": top.get("objective"),
        "bounds_refer_to_scenario": worst.scenario if worst else None,
        "n_episodes": worst.n_episodes if worst else None,
        "uncertainty_reliability": worst.reliability if worst else None,
        "cost_optimization_available": cost["cost_optimization_available"],
        "hard_constraints_satisfied": (all(limits[f"{s}|{selected}"]["hard_constraints_satisfied"]
                                           for s in spec.scenarios) if selected in ACTION_INDEX else
                                       all(b["hard_limits"]["hard_constraints_satisfied"] for b in baseline.values())),
        "model_warnings": sel_warnings.to_dict("records"),
        "all_model_warnings": warnings.to_dict("records"),
        "evidence": ev,
        "alternatives": [_alternative(a) for a in ranked],
        "ranking": [{"rank": i + 1, **_alternative(a)} for i, a in enumerate(ranked)],
        # per-action, per-scenario evidence cells behind every ranked alternative (display/audit only)
        "action_cells": {a: [c.as_dict() for c in cells[a]] for a in actions},
        "no_intervention": {"status": BASELINE, "risk_reduction": 0.0, "per_scenario": baseline},
        "selected_aggregate": agg_sel,
        "risk_only_selection": risk_choice.action_id if risk_choice else None,
        "cost": cost,
        "utility": utility,
        "pareto": pareto,
        "hard_constraints": {"configured": bool(request.hard_limits), "n_limits": len(request.hard_limits),
                             "limits": [lim.__dict__ for lim in request.hard_limits],
                             "rejected_actions": sorted({a.action_id for a in aggs if a.status == REJECTED_CONSTRAINT})},
        "excluded_actions": list(request.excluded_actions),
        "policy": {**policy.__dict__, "status_rules": STATUS_RULES, "envelope_note": ENVELOPE_NOTE},
        "abstention_reason": reason,
        "direct_edge_claimed": False,
        "search_scope": SEARCH_SCOPE_STATEMENT,
        "validity_warning": VALIDITY_STATEMENT,
        "evidence_package": {"directory": pkg.directory.name, "run_id": pkg.metadata.get("run_id"),
                             "seeds": pkg.metadata.get("seeds"),
                             "model_specification": pkg.metadata.get("model_specification")},
    }
    d["reasoning_trace"] = build_trace(d)
    return d
