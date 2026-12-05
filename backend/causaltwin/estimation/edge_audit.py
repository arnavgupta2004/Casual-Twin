"""Interventional audit of Phase 2 discovery candidates.

Candidates come from Phase 2 *discovery outputs only*: the pooled PCMCI+ graph,
the episode-subsample stability table and, when available, per-scenario
graphs. Evaluation files in the same folder (``edge_evaluation.csv``,
``graph_metrics.json``) and the ground-truth columns of ``edge_stability.csv``
(``in_ground_truth``, ``true_direction``) are never read: see
:data:`ALLOWED_STABILITY_COLUMNS`.

Each candidate is tested with the pulse-response tensor: a lag-0 candidate at
horizon 0, a lag-1 candidate at horizon 1. Contemporaneous candidates are
tested in both orientations. The result says whether a **total** intervention
response was seen at that horizon. It does not say whether the edge is
direct: a response through a mediator also counts as total influence.
Whether a direct edge exists is decided only offline, in
:mod:`causaltwin.evaluation.intervention_validation`.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from causaltwin.estimation.config import InferenceConfig
from causaltwin.estimation.effect_estimators import (
    STATUS_DETECTED,
    STATUS_EXACT_ZERO,
    STATUS_INCONCLUSIVE,
    STATUS_NEGLIGIBLE,
)

#: The only columns read from ``edge_stability.csv`` (it also holds evaluation columns).
ALLOWED_STABILITY_COLUMNS = ("source", "target", "lag", "adjacency_frequency", "forward_frequency",
                             "backward_frequency", "unoriented_frequency", "conflicting_frequency",
                             "stability_class", "n_resamples")
#: The only columns read from the pooled ``discovered_edges.csv``.
ALLOWED_EDGE_COLUMNS = ("source", "target", "lag", "edge_type", "mark", "statistic", "p_value", "q_value")

SUPPORTED = "INTERVENTIONAL_INFLUENCE_SUPPORTED"
NOT_DETECTED = "NO_INFLUENCE_DETECTED"
INCONCLUSIVE = "INCONCLUSIVE"
SCENARIO_DEPENDENT = "SCENARIO_DEPENDENT"
MISALIGNED = "TEMPORALLY_MISALIGNED"


def _key(source: str, target: str, lag: int) -> tuple[int, str, str]:
    """Candidate identity: ordered for lagged links, unordered for contemporaneous adjacencies."""
    if lag == 0:
        a, b = sorted((source, target))
        return (0, a, b)
    return (lag, source, target)


def load_scenario_graphs(directory: Path) -> dict[str, list[dict[str, object]]] | None:
    """Per-scenario discovered edges, if ``directory`` holds ``<SCENARIO>.json`` graph files."""
    if not directory.is_dir():
        return None
    graphs = {}
    for path in sorted(directory.glob("*.json")):
        doc = json.loads(path.read_text())
        # a regenerated graph is used only if it reproduced the stored Phase 2 metrics exactly
        if "graph" in doc and "scenario" in doc and doc.get("reproduces_phase2_metrics", True):
            graphs[str(doc["scenario"])] = list(doc["graph"]["edges"])
    return graphs or None


def load_candidates(phase2_dir: Path, scenario_graph_dir: Path | None = None) -> pd.DataFrame:
    """Candidate relationships with evidence provenance, from Phase 2 discovery artifacts only."""
    pooled = pd.read_csv(phase2_dir / "discovered_edges.csv", usecols=list(ALLOWED_EDGE_COLUMNS))
    stab = pd.read_csv(phase2_dir / "edge_stability.csv",
                       usecols=lambda c: c in ALLOWED_STABILITY_COLUMNS)
    scen = load_scenario_graphs(scenario_graph_dir or phase2_dir / "scenario_graphs")

    cands: dict[tuple[int, str, str], dict[str, object]] = {}

    def entry(source: str, target: str, lag: int) -> dict[str, object]:
        k = _key(source, target, lag)
        if k not in cands:
            cands[k] = {"original_lag": lag, "node_a": k[1], "node_b": k[2], "pooled_discovery": False,
                        "edge_type": None, "original_orientation": None, "pooled_source": None,
                        "pooled_target": None, "pooled_test_statistic": np.nan, "pooled_q_value": np.nan,
                        "stability_frequency": 0.0, "stability_class": "not_observed",
                        "stability_forward_frequency": np.nan, "stability_backward_frequency": np.nan,
                        "stability_unoriented_frequency": np.nan, "stability_conflicting_frequency": np.nan,
                        "scenario_vote_count": np.nan, "scenarios_discovered": None, "provenance": []}
        return cands[k]

    for r in pooled.itertuples(index=False):
        e = entry(r.source, r.target, int(r.lag))
        e.update(pooled_discovery=True, edge_type=r.edge_type, original_orientation=r.mark,
                 pooled_source=r.source, pooled_target=r.target, pooled_test_statistic=float(r.statistic),
                 pooled_q_value=float(r.q_value))
        e["provenance"].append("pooled_pcmciplus")  # type: ignore[union-attr]
    for r in stab.itertuples(index=False):
        e = entry(r.source, r.target, int(r.lag))
        # stability frequencies are stored relative to (source, target) as listed in the stability table
        fwd, bwd = float(r.forward_frequency), float(r.backward_frequency)
        if int(r.lag) == 0 and (r.source, r.target) != (e["node_a"], e["node_b"]):
            fwd, bwd = bwd, fwd
        e.update(stability_frequency=float(r.adjacency_frequency), stability_class=r.stability_class,
                 stability_forward_frequency=fwd, stability_backward_frequency=bwd,
                 stability_unoriented_frequency=float(r.unoriented_frequency),
                 stability_conflicting_frequency=float(r.conflicting_frequency))
        e["provenance"].append("episode_subsample_stability")  # type: ignore[union-attr]
    if scen is not None:
        for e in cands.values():
            e["scenario_vote_count"] = 0
            e["scenarios_discovered"] = ""
        for scenario, edges in scen.items():
            for ed in edges:
                e = entry(str(ed["source"]), str(ed["target"]), int(ed["lag"]))
                if pd.isna(e["scenario_vote_count"]):
                    e["scenario_vote_count"], e["scenarios_discovered"] = 0, ""
                e["scenario_vote_count"] = int(e["scenario_vote_count"]) + 1
                e["scenarios_discovered"] = ";".join(filter(None, [str(e["scenarios_discovered"]), scenario]))
                if "per_scenario_pcmciplus" not in e["provenance"]:  # type: ignore[operator]
                    e["provenance"].append("per_scenario_pcmciplus")  # type: ignore[union-attr]
    frame = pd.DataFrame(cands.values())
    frame["provenance"] = frame["provenance"].map(lambda p: ";".join(p))
    frame["scenario_votes_available"] = scen is not None
    frame["candidate_id"] = [f"L{r.original_lag}:{r.node_a}|{r.node_b}" for r in frame.itertuples()]
    frame["priority"] = np.select(
        [frame["stability_class"].eq("stable"), frame["stability_class"].eq("unstable"), frame["pooled_discovery"],
         frame["provenance"].eq("per_scenario_pcmciplus")],
        ["high (stable)", "medium (unstable)", "medium (pooled, rare in resamples)", "low (per-scenario only)"],
        default="low (rare)")
    return frame.sort_values(["original_lag", "node_a", "node_b"]).reset_index(drop=True)


def candidate_tests(candidates: pd.DataFrame) -> pd.DataFrame:
    """Expand candidates into (source -> target, horizon) tests.

    * lag 1: one test, source -> target at horizon 1 (lag-1 links are directed in PCMCI+);
    * lag 0: both orientations at horizon 0. ``orientation_role`` records whether the tested
      direction matches the pooled discovery (``as_discovered``), opposes it (``reverse_of_discovered``)
      or the pooled mark was unresolved / absent (``unresolved``).
    """
    rows = []
    for c in candidates.itertuples(index=False):
        if c.original_lag == 1:
            rows.append({**c._asdict(), "tested_source": c.node_a, "tested_target": c.node_b, "tested_horizon": 1,
                         "orientation_role": "as_discovered"})
            continue
        directed = c.pooled_discovery and c.original_orientation == "-->"
        for s, t in ((c.node_a, c.node_b), (c.node_b, c.node_a)):
            if directed:
                role = "as_discovered" if (s, t) == (c.pooled_source, c.pooled_target) else "reverse_of_discovered"
            else:
                role = "unresolved"
            rows.append({**c._asdict(), "tested_source": s, "tested_target": t, "tested_horizon": 0,
                         "orientation_role": role})
    return pd.DataFrame(rows)


def classify(per_scenario: pd.DataFrame, tested_horizon: int) -> tuple[str, dict[str, object]]:
    """Aggregate per-scenario response statuses of one test into a classification.

    Rules (documented in ``docs/causal_effect_methodology.md``):

    1. DETECTED in every scenario with one sign -> INTERVENTIONAL_INFLUENCE_SUPPORTED
    2. DETECTED in some scenarios only, or with opposite signs -> SCENARIO_DEPENDENT
    3. never DETECTED at the tested horizon, but DETECTED at another horizon -> TEMPORALLY_MISALIGNED
    4. EXACT_ZERO or NEGLIGIBLE in every scenario at the tested horizon -> NO_INFLUENCE_DETECTED
    5. otherwise -> INCONCLUSIVE
    """
    at = per_scenario[per_scenario["horizon"] == tested_horizon]
    det = at[at["response_status"] == STATUS_DETECTED]
    other = per_scenario[(per_scenario["horizon"] != tested_horizon)
                         & (per_scenario["response_status"] == STATUS_DETECTED)]
    signs = set(np.sign(det["effect_mean"]))
    profile = per_scenario.assign(a=per_scenario["standardized_effect"].abs()).groupby("horizon")["a"].median()
    info: dict[str, object] = {
        "n_scenarios_tested": int(at["scenario"].nunique()),
        "n_scenarios_detected": int(det["scenario"].nunique()),
        "n_scenarios_exact_zero": int((at["response_status"] == STATUS_EXACT_ZERO).sum()),
        "n_scenarios_negligible": int((at["response_status"] == STATUS_NEGLIGIBLE).sum()),
        "n_scenarios_inconclusive": int((at["response_status"] == STATUS_INCONCLUSIVE).sum()),
        "scenarios_detected": ";".join(det["scenario"]),
        "effect_sign": "+" if signs == {1.0} else "-" if signs == {-1.0} else "mixed" if signs else "",
        "median_standardized_effect": float(at["standardized_effect"].median()),
        "max_abs_standardized_effect": float(at["standardized_effect"].abs().max()),
        "min_q_value": float(at["q_value"].min()),
        "detected_at_other_horizons": ";".join(map(str, sorted(other["horizon"].unique()))),
        "peak_horizon": int(profile.idxmax()) if profile.notna().any() and profile.max() > 0 else None,
    }
    if info["n_scenarios_tested"] == 0:
        return INCONCLUSIVE, info
    if len(det) == info["n_scenarios_tested"] and len(signs) == 1:
        return SUPPORTED, info
    if len(det) > 0:
        return SCENARIO_DEPENDENT, info
    if not other.empty:
        return MISALIGNED, info
    if info["n_scenarios_exact_zero"] + info["n_scenarios_negligible"] == info["n_scenarios_tested"]:
        return NOT_DETECTED, info
    return INCONCLUSIVE, info


def audit_candidates(candidates: pd.DataFrame, responses: pd.DataFrame, view: str = "latent",
                     inference: InferenceConfig = InferenceConfig()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Classify every candidate test with the pulse-response tensor.

    Returns ``(audit, by_scenario)``. ``audit`` has one row per tested orientation, with
    ``total_influence_supported`` (estimation output). It deliberately has no direct-edge
    field: ``direct_edge_confirmed_by_reference`` and ``indirect_path_confirmed_by_reference``
    are added only by the evaluation layer.
    """
    tests = candidate_tests(candidates)
    r = responses[responses["view"] == view]
    idx = r.set_index(["source", "target"]).sort_index()
    out, by_scen = [], []
    for t in tests.itertuples(index=False):
        prof = idx.loc[(t.tested_source, t.tested_target)].reset_index()
        cls, info = classify(prof, t.tested_horizon)
        out.append({**t._asdict(), "classification": cls,
                    "total_influence_supported": cls in (SUPPORTED, SCENARIO_DEPENDENT),
                    "effect_type": "total_interventional_response", "data_view": view, **info})
        at = prof[prof["horizon"] == t.tested_horizon]
        for a in at.itertuples(index=False):
            by_scen.append({"candidate_id": t.candidate_id, "tested_source": t.tested_source,
                            "tested_target": t.tested_target, "tested_horizon": t.tested_horizon,
                            "scenario": a.scenario, "effect_mean": a.effect_mean, "ci95_low": a.ci95_low,
                            "ci95_high": a.ci95_high, "standardized_effect": a.standardized_effect,
                            "q_value": a.q_value, "response_status": a.response_status})
    audit = pd.DataFrame(out)
    audit["materiality_threshold"] = inference.materiality_threshold
    audit["fdr_alpha"] = inference.fdr_alpha
    return audit, pd.DataFrame(by_scen)


def per_scenario_edge_votes(candidates: pd.DataFrame, audit: pd.DataFrame, by_scenario: pd.DataFrame) -> pd.DataFrame:
    """Per-edge consensus summary used to *prioritise* experiments (consensus is not causal proof)."""
    rows = []
    for c in candidates.itertuples(index=False):
        a = audit[audit["candidate_id"] == c.candidate_id]
        b = by_scenario[(by_scenario["candidate_id"] == c.candidate_id)
                        & (by_scenario["response_status"] == STATUS_DETECTED)]
        n_int = int(b["scenario"].nunique())
        rows.append({
            "candidate_id": c.candidate_id, "original_lag": c.original_lag,
            "pooled_source": c.pooled_source, "pooled_target": c.pooled_target,
            "node_a": c.node_a, "node_b": c.node_b, "original_orientation": c.original_orientation,
            "in_pooled_graph": c.pooled_discovery,
            "n_scenarios_discovered": c.scenario_vote_count,
            "scenario_votes_available": c.scenario_votes_available,
            "n_scenarios_stable": np.nan,  # stability was resampled on pooled data only in Phase 2
            "pooled_stability_frequency": c.stability_frequency, "pooled_stability_class": c.stability_class,
            "n_scenarios_interventional_support": n_int,
            "interventional_support_orientations": ";".join(
                f"{s}->{t}" for s, t, ok in zip(a["tested_source"], a["tested_target"],
                                                a["total_influence_supported"], strict=True) if ok),
            "interventional_support_scenario_specific": 0 < n_int < 5,
            "note": "consensus prioritises experiments; it does not establish causality",
        })
    return pd.DataFrame(rows)
