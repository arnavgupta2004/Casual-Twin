"""Offline validation of Phase 4 decisions (EVALUATION ONLY).

Two independent checks that the decision engine never sees:

* **Reference outcomes.** Every action is re-run in every scenario with a large
  number of episodes and a new seed. Decisions are scored against these
  reference means: was a selected action actually beneficial (in every
  scenario of a robust set)? Was a rejected-harmful action actually harmful?
  What is the regret against the best action under the reference means?
* **Causal pathway.** Using the synthetic ground-truth graph: does each action
  variable have a directed path to ``failure_risk``, and is it a *direct*
  parent? (None is: ``failure_risk`` depends only on six physical stressors,
  so every recommended action works through mediators, as the traces state.)
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from causaltwin.estimation.action_catalog import ACTION_INDEX
from causaltwin.evaluation.ground_truth import load_ground_truth_document
from causaltwin.optimization.action_evaluation import run_action_experiment
from causaltwin.optimization.config import ExperimentConfig


def reference_effects(scenarios: tuple[str, ...], actions: tuple[str, ...], seed: int, n_episodes: int,
                      cfg: ExperimentConfig) -> pd.DataFrame:
    rows = []
    for s in scenarios:
        for a in actions:
            per, _, _ = run_action_experiment(s, a, seed, n_episodes, cfg)
            d = per["risk_reduction"]
            rows.append({"scenario": s, "action_id": a, "reference_mean": float(d.mean()),
                         "reference_se": float(d.std(ddof=1) / len(d) ** 0.5), "reference_n_episodes": len(d),
                         "reference_seed": seed})
    return pd.DataFrame(rows)


def _ref(ref: pd.DataFrame) -> dict[tuple[str, str], float]:
    return {(r.scenario, r.action_id): r.reference_mean for r in ref.itertuples(index=False)}


def score_decisions(decisions: list[dict[str, Any]], ref: pd.DataFrame) -> pd.DataFrame:
    """Per decision: is the selected action beneficial under the reference, and what is the regret?"""
    m = _ref(ref)
    rows = []
    for d in decisions:
        S = d["scenarios"]
        actions = [r["action_id"] for r in d["ranking"]]

        def value(a: str, S: list[str] = S, d: dict[str, Any] = d) -> float:
            if d["scenario_mode"] == "weighted":
                return sum(d["scenario_probabilities"][s] * m[(s, a)] for s in S)
            return min(m[(s, a)] for s in S)  # known (single) or robust (worst case)

        oracle = max(actions, key=value)
        sel = d["selected_action"]
        sel_val = 0.0 if sel in (None, "NO_INTERVENTION") else value(sel)
        rows.append({
            "request": d["request"], "decision": d["decision"], "selected_action": sel,
            "reference_value_of_selected": sel_val,
            "selected_beneficial_in_all_scenarios": (None if sel in (None, "NO_INTERVENTION")
                                                     else all(m[(s, sel)] > 0 for s in S)),
            "oracle_action_by_reference": oracle, "oracle_reference_value": value(oracle),
            "regret": max(value(oracle), 0.0) - sel_val,
            "value_definition": "weighted mean" if d["scenario_mode"] == "weighted" else "min over scenarios",
        })
    return pd.DataFrame(rows)


def score_rejections(decisions: list[dict[str, Any]], ref: pd.DataFrame) -> pd.DataFrame:
    """For known-scenario decisions: reference mean of every action by its status."""
    m = _ref(ref)
    rows = []
    for d in decisions:
        if d["scenario_mode"] != "known":
            continue
        s = d["scenarios"][0]
        for r in d["ranking"]:
            rows.append({"scenario": s, "action_id": r["action_id"], "status": r["status"],
                         "engine_point_estimate": r["point_estimate"], "reference_mean": m[(s, r["action_id"])],
                         "reference_sign_agrees_with_rejection": (m[(s, r["action_id"])] < 0
                                                                  if r["status"] == "REJECTED_HARMFUL" else None)})
    return pd.DataFrame(rows)


def causal_pathways() -> pd.DataFrame:
    """Reference-graph check: direct parent of failure_risk? any directed (time-unrolled) path?"""
    doc = load_ground_truth_document()
    edges = [(e["source"], e["target"]) for e in doc["contemporaneous_edges"]]
    edges += [(e["source"], e["target"]) for e in doc["lagged_edges"]]
    parents = {s for s, t in edges if t == "failure_risk"}
    rows = []
    for aid, a in ACTION_INDEX.items():
        seen, frontier = {a.variable}, [a.variable]
        while frontier:
            v = frontier.pop()
            for s, t in edges:
                if s == v and t not in seen:
                    seen.add(t)
                    frontier.append(t)
        rows.append({"action_id": aid, "variable": a.variable, "direct_parent_of_failure_risk": a.variable in parents,
                     "directed_path_to_failure_risk": "failure_risk" in seen,
                     "failure_risk_parents": ";".join(sorted(parents))})
    return pd.DataFrame(rows)
