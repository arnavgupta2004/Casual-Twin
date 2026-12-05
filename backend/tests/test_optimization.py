"""Phase 4: scenario-aware recommendation and optimisation engine.

Most tests run on a small, hand-built evidence package whose action outcomes are
known by construction, so every decision rule can be checked exactly. A few tests
run real (tiny) paired simulations to check reproducibility and the screening /
confirmation split.
"""

from __future__ import annotations

import ast
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from app.core.config import Settings, get_settings
from app.main import app
from causaltwin.estimation.action_catalog import ACTION_INDEX
from causaltwin.estimation.config import SCENARIOS
from causaltwin.optimization import (
    NO_INTERVENTION,
    VALIDITY_STATEMENT,
    CostProfile,
    DecisionPolicy,
    DecisionRequest,
    EvidenceError,
    ExperimentConfig,
    HardLimit,
    InputValidationError,
    ReliabilityThresholds,
    ScenarioSpec,
    load_optimization_package,
    load_phase3_evidence,
    recommend,
)
from causaltwin.optimization.action_evaluation import (
    run_action_experiment,
    run_experiments,
)
from causaltwin.optimization.config import (
    ACTION_IDS,
    FORBIDDEN_COLUMNS,
    MODEL_REFERENCES,
)
from causaltwin.optimization.cost_model import NO_COST_NOTE
from causaltwin.optimization.evidence_loader import (
    DIAGNOSTIC_COLUMNS,
    PACKAGE_FILES,
    VARIABLE_EFFECT_COLUMNS,
)
from causaltwin.optimization.pareto import dominates, pareto_front
from causaltwin.optimization.serialization import (
    REQUIRED_OUTPUTS,
    jsonable,
    model_specification_fingerprint,
    write_csv,
    write_json,
)
from causaltwin.optimization.uncertainty_policy import (
    CONFIRMATION_REQUIRED,
    FLAG_HEAVY_TAIL,
    FLAG_UNDERCOVERAGE,
    FLAG_ZERO_INFLATED,
    HIGHER_RELIABILITY,
    INSUFFICIENT_SAMPLE,
    REDUCED_RELIABILITY,
    classify_reliability,
    decision_bounds,
    episode_diagnostics,
    needs_confirmation,
    reliability_flags,
)
from causaltwin.simulator.variables import VARIABLE_INDEX
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
OPT_DIR = REPO_ROOT / "backend" / "causaltwin" / "optimization"
PHASE3_DIR = REPO_ROOT / "docs" / "causal_evidence_artifacts"

BLOCK, PUMP, BEAR, OVER, NORM = ("COOLING_BLOCKAGE", "PUMP_DEGRADATION", "BEARING_WEAR", "OVERLOAD_CONDITION",
                                 "NORMAL_OPERATION")

# ---------------------------------------------------------------------------------------------
# Deterministic fixture package with known action outcomes
# (mean risk reduction, envelope lower, envelope upper, reliability, n)
# ---------------------------------------------------------------------------------------------

DEFAULT_CELL = (0.0, -0.001, 0.001, HIGHER_RELIABILITY, 400)  # -> NO_BENEFIT_DETECTED
KNOWN_CELLS: dict[tuple[str, str], tuple[float, float, float, str, int]] = {
    # helps in blockage and (less) in pump degradation: the robust choice for {blockage, pump}
    (BLOCK, "CLEAN_EXCHANGER"): (0.10, 0.08, 0.12, HIGHER_RELIABILITY, 400),
    (PUMP, "CLEAN_EXCHANGER"): (0.02, 0.015, 0.025, HIGHER_RELIABILITY, 400),
    # best in pump degradation, confidently harmful in blockage
    (BLOCK, "COOLANT_COMMAND_100"): (-0.05, -0.07, -0.03, HIGHER_RELIABILITY, 400),
    (PUMP, "COOLANT_COMMAND_100"): (0.15, 0.12, 0.18, HIGHER_RELIABILITY, 400),
    # positive mean, negative lower bound
    (PUMP, "REPLACE_PUMP"): (0.05, -0.01, 0.11, HIGHER_RELIABILITY, 400),
    # bearing wear: only a possible benefit -> abstain
    (BEAR, "REPLACE_BEARING"): (0.03, -0.02, 0.08, HIGHER_RELIABILITY, 400),
    # overload: only a negligible benefit -> no action supported
    (OVER, "REDUCE_LOAD_065"): (0.005, 0.003, 0.007, HIGHER_RELIABILITY, 400),
    # reduced reliability: inflated bounds (x2) turn [0.01, 0.07] into [-0.02, 0.10]
    (BLOCK, "REDUCE_LOAD_050"): (0.04, 0.01, 0.07, REDUCED_RELIABILITY, 400),
    # reduced reliability but still clear of zero after inflation -> conditional
    (BLOCK, "REDUCE_LOAD_065"): (0.06, 0.05, 0.07, REDUCED_RELIABILITY, 400),
    # insufficient sample in normal operation -> inconclusive
    (NORM, "COOLANT_COMMAND_090"): (0.02, 0.01, 0.03, INSUFFICIENT_SAMPLE, 10),
}
#: coolant_pressure in blockage: CLEAN_EXCHANGER pushes the window mean above the model reference (3.0 bar)
PRESSURE_REF = next(r.reference for r in MODEL_REFERENCES if r.variable == "coolant_pressure")


def _diag_rows() -> pd.DataFrame:
    rows = []
    for s in SCENARIOS:
        for a in ACTION_IDS:
            m, lo, hi, rel, n = KNOWN_CELLS.get((s, a), DEFAULT_CELL)
            k = 1.0 if rel == HIGHER_RELIABILITY else 2.0
            t = ACTION_INDEX[a]
            rows.append({
                "scenario": s, "action_id": a, "intervention_variable": t.variable, "intervention_value": t.value,
                "evidence_stage": "confirmation", "seed": 9191, "n_episodes": n, "baseline_mean_risk": 0.30,
                "intervened_mean_risk": 0.30 - m, "mean_risk_reduction": m, "sd": 0.05, "se": 0.0025,
                "skewness": 0.0, "excess_kurtosis": 0.0, "zero_fraction": 0.0, "median": m, "mad": 0.05,
                "t_ci_low": lo, "t_ci_high": hi, "bootstrap_ci_low": lo, "bootstrap_ci_high": hi,
                "conservative_lower": lo, "conservative_upper": hi, "decision_lower": m - k * (m - lo),
                "decision_upper": m + k * (hi - m), "reliability": rel,
                "reliability_flags": "" if rel == HIGHER_RELIABILITY else FLAG_UNDERCOVERAGE,
            })
    return pd.DataFrame(rows, columns=list(DIAGNOSTIC_COLUMNS))


def _variable_rows() -> pd.DataFrame:
    rows = []
    for s in SCENARIOS:
        for a in ACTION_IDS:
            for ref in MODEL_REFERENCES:
                v = ref.reference * (0.9 if ref.direction == "above" else 1.1)  # safely within the reference
                base, new, peak = v, v, v * 1.05
                if ref.variable == "coolant_pressure" and s == BLOCK and a == "CLEAN_EXCHANGER":
                    new, peak = PRESSURE_REF + 0.2, PRESSURE_REF + 0.6
                rows.append({
                    "scenario": s, "action_id": a, "variable": ref.variable,
                    "unit": VARIABLE_INDEX[ref.variable].unit, "baseline_window_mean": base,
                    "intervened_window_mean": new, "mean_change": new - base, "ci_low": new - base - 0.01,
                    "ci_high": new - base + 0.01, "intervened_mean_ci_low": new - 0.01,
                    "intervened_mean_ci_high": new + 0.01, "intervened_peak_max": peak,
                    "intervened_trough_min": new * 0.95, "baseline_peak_max": base * 1.05,
                    "baseline_trough_min": base * 0.95, "n_episodes": 400,
                })
    return pd.DataFrame(rows, columns=list(VARIABLE_EFFECT_COLUMNS))


def _supporting() -> dict:
    return {a: {"intervention_variable": ACTION_INDEX[a].variable, "direct_edge_to_failure_risk_claimed": False,
                "pulse_detected_downstream_variables": {s: ["coolant_pressure"] for s in SCENARIOS}}
            for a in ACTION_IDS}


def write_fixture_package(directory: Path) -> Path:
    write_csv(_diag_rows(), directory / "action_reliability_diagnostics.csv")
    write_csv(_variable_rows(), directory / "action_variable_effects.csv")
    write_json(_supporting(), directory / "supporting_evidence.json")
    write_json({"run_id": "fixture", "seeds": {"screening": 9090, "confirmation": 9191, "bootstrap": 9292},
                "model_specification": model_specification_fingerprint(),
                "optimization_configuration": {"decision_policy": {"materiality_risk_reduction": 0.01,
                                                                   "reduced_reliability_inflation": 2.0}}},
               directory / "run_metadata.json")
    return directory


@pytest.fixture(scope="module")
def pkg_dir(tmp_path_factory) -> Path:
    return write_fixture_package(tmp_path_factory.mktemp("opt_pkg"))


@pytest.fixture(scope="module")
def pkg(pkg_dir):
    return load_optimization_package(pkg_dir)


def decide(pkg, spec, **kw):
    return recommend(pkg, DecisionRequest(spec, **kw))


def status_of(decision, action_id):
    return next(r["status"] for r in decision["ranking"] if r["action_id"] == action_id)


def cost_profile(weights=None, **over):
    entries = [{"action_id": a, "direct_cost": float(100 * (i + 1)), "downtime_minutes": float(10 * (7 - i))}
               for i, a in enumerate(ACTION_IDS)]
    d = {"source": "unit-test operator sheet", "currency": "EUR", "entries": entries, "weights": weights}
    d.update(over)
    return CostProfile.from_dict(d)


# ---------------------------------------------------------------------------------------------
# 1-4  evidence loading and validation
# ---------------------------------------------------------------------------------------------


def test_evidence_package_loading(pkg) -> None:
    assert pkg.scenarios == SCENARIOS
    assert len(pkg.diagnostics) == len(SCENARIOS) * len(ACTION_IDS)
    assert pkg.row(BLOCK, "CLEAN_EXCHANGER")["mean_risk_reduction"] == pytest.approx(0.10)


@pytest.mark.skipif(not PHASE3_DIR.is_dir(), reason="Phase 3 artifacts not present")
def test_phase3_evidence_loads_and_validates() -> None:
    ev = load_phase3_evidence(PHASE3_DIR)
    prov = ev.provenance()
    assert set(ev.action_effects["action_id"]) == set(ACTION_IDS)
    assert set(SCENARIOS) <= set(ev.action_effects["scenario"])
    assert not any(f in json.dumps(prov) for f in ("ground_truth_dag.json", "evaluation_summary.json"))


@pytest.mark.parametrize("missing", PACKAGE_FILES)
def test_missing_file_is_reported(pkg_dir, tmp_path, missing) -> None:
    d = tmp_path / "pkg"
    shutil.copytree(pkg_dir, d)
    (d / missing).unlink()
    with pytest.raises(EvidenceError, match="missing"):
        load_optimization_package(d)


def test_missing_package_directory(tmp_path) -> None:
    with pytest.raises(EvidenceError, match="not found"):
        load_optimization_package(tmp_path / "nope")


def test_phase3_missing_files_reported(tmp_path) -> None:
    with pytest.raises(EvidenceError):
        load_phase3_evidence(tmp_path)


def _corrupt(pkg_dir: Path, tmp_path: Path, fn) -> Path:
    d = tmp_path / "pkg"
    shutil.copytree(pkg_dir, d)
    f = d / "action_reliability_diagnostics.csv"
    frame = pd.read_csv(f)
    write_csv(fn(frame), f)
    return d


def test_invalid_schema_missing_column(pkg_dir, tmp_path) -> None:
    d = _corrupt(pkg_dir, tmp_path, lambda f: f.drop(columns=["conservative_lower"]))
    with pytest.raises(EvidenceError, match="conservative_lower"):
        load_optimization_package(d)


def test_invalid_schema_non_finite(pkg_dir, tmp_path) -> None:
    def bad(f):
        f.loc[0, "mean_risk_reduction"] = np.inf
        return f
    with pytest.raises(EvidenceError):
        load_optimization_package(_corrupt(pkg_dir, tmp_path, bad))


def test_forbidden_ground_truth_column_rejected(pkg_dir, tmp_path) -> None:
    d = _corrupt(pkg_dir, tmp_path, lambda f: f.assign(reference_direct_edge=True))
    with pytest.raises(EvidenceError, match="reference_direct_edge"):
        load_optimization_package(d)


def test_action_coverage_validation(pkg_dir, tmp_path) -> None:
    d = _corrupt(pkg_dir, tmp_path, lambda f: f[f["action_id"] != "REPLACE_PUMP"])
    with pytest.raises(EvidenceError):
        load_optimization_package(d)


def test_template_mismatch_rejected(pkg_dir, tmp_path) -> None:
    def bad(f):
        f.loc[f["action_id"] == "REDUCE_LOAD_065", "intervention_value"] = 0.7
        return f
    with pytest.raises(EvidenceError, match="catalogue"):
        load_optimization_package(_corrupt(pkg_dir, tmp_path, bad))


def test_model_fingerprint_mismatch_rejected(pkg_dir, tmp_path) -> None:
    d = tmp_path / "pkg"
    shutil.copytree(pkg_dir, d)
    meta = json.loads((d / "run_metadata.json").read_text())
    meta["model_specification"]["simulation_parameters_sha256"] = "deadbeef"
    write_json(meta, d / "run_metadata.json")
    with pytest.raises(EvidenceError, match="parameterisation"):
        load_optimization_package(d)


def test_scenario_mismatch_handling(pkg_dir, tmp_path) -> None:
    d = _corrupt(pkg_dir, tmp_path, lambda f: f[f["scenario"] != OVER])
    partial = load_optimization_package(d)
    with pytest.raises(EvidenceError, match="no results for scenarios"):
        decide(partial, ScenarioSpec.known(OVER))
    with pytest.raises(InputValidationError, match="unknown scenarios"):
        ScenarioSpec.known("FROZEN_LAKE")


# ---------------------------------------------------------------------------------------------
# 5-9  diagnostics, reliability, envelope, reproducibility
# ---------------------------------------------------------------------------------------------


def test_episode_level_diagnostics() -> None:
    d = np.random.default_rng(0).normal(0.05, 0.02, 200)
    g = episode_diagnostics(d, confidence=0.95, bootstrap_replicates=500, bootstrap_seed=1)
    assert g.n == 200 and g.mean == pytest.approx(d.mean())
    assert g.sd == pytest.approx(d.std(ddof=1)) and g.se == pytest.approx(g.sd / np.sqrt(200))
    assert g.median == pytest.approx(np.median(d))
    assert g.t_ci_low < g.mean < g.t_ci_high and g.bootstrap_ci_low < g.mean < g.bootstrap_ci_high
    assert abs(g.skewness) < 0.5 and abs(g.excess_kurtosis) < 1.0 and g.zero_fraction == 0.0
    again = episode_diagnostics(d, confidence=0.95, bootstrap_replicates=500, bootstrap_seed=1)
    assert again == g


def test_heavy_tail_detection() -> None:
    d = np.random.default_rng(1).standard_t(2, 400) * 0.01 + 0.05
    g = episode_diagnostics(d, confidence=0.95, bootstrap_replicates=300, bootstrap_seed=2)
    assert FLAG_HEAVY_TAIL in reliability_flags(g, NORM, ReliabilityThresholds())


def test_zero_inflation_detection() -> None:
    rng = np.random.default_rng(2)
    d = np.where(rng.random(300) < 0.3, 0.0, rng.normal(0.05, 0.01, 300))
    g = episode_diagnostics(d, confidence=0.95, bootstrap_replicates=300, bootstrap_seed=3)
    assert g.zero_fraction == pytest.approx((d == 0).mean())
    assert FLAG_ZERO_INFLATED in reliability_flags(g, NORM, ReliabilityThresholds())
    zeros = episode_diagnostics(np.zeros(50), confidence=0.95, bootstrap_replicates=300, bootstrap_seed=3)
    assert FLAG_ZERO_INFLATED not in reliability_flags(zeros, NORM, ReliabilityThresholds())


def test_conservative_envelope_contains_both_intervals() -> None:
    d = np.random.default_rng(3).exponential(0.05, 120) - 0.02
    g = episode_diagnostics(d, confidence=0.95, bootstrap_replicates=500, bootstrap_seed=4)
    assert g.conservative_lower == min(g.t_ci_low, g.bootstrap_ci_low)
    assert g.conservative_upper == max(g.t_ci_high, g.bootstrap_ci_high)
    pol = DecisionPolicy()
    assert decision_bounds(g, HIGHER_RELIABILITY, pol) == (g.conservative_lower, g.conservative_upper)
    lo, hi = decision_bounds(g, REDUCED_RELIABILITY, pol)
    assert lo == pytest.approx(g.mean - 2 * (g.mean - g.conservative_lower))
    assert hi == pytest.approx(g.mean + 2 * (g.conservative_upper - g.mean))


def test_documented_undercoverage_flag_and_confirmation_rule() -> None:
    d = np.random.default_rng(4).normal(0.05, 0.01, 200)
    g = episode_diagnostics(d, confidence=0.95, bootstrap_replicates=300, bootstrap_seed=5)
    th = ReliabilityThresholds()
    assert FLAG_UNDERCOVERAGE in reliability_flags(g, BLOCK, th)   # documented coverage 0.696
    assert reliability_flags(g, NORM, th) == []                    # documented coverage 0.946
    assert needs_confirmation(g, ["X"]) and not needs_confirmation(g, [])
    straddle = episode_diagnostics(np.random.default_rng(5).normal(0.0, 0.01, 200), confidence=0.95,
                                   bootstrap_replicates=300, bootstrap_seed=6)
    assert needs_confirmation(straddle, [])
    assert classify_reliability(g, ["X"], True, th) == CONFIRMATION_REQUIRED
    assert classify_reliability(g, ["X"], False, th) == REDUCED_RELIABILITY


def test_experiment_seeds_validated() -> None:
    with pytest.raises(ValueError, match="Phase 3"):
        ExperimentConfig(screening_seed=3030)
    with pytest.raises(ValueError, match="differ"):
        ExperimentConfig(screening_seed=9090, confirmation_seed=9090)


def test_confirmation_experiment_reproducibility() -> None:
    cfg = ExperimentConfig(screening_episodes=6, confirmation_episodes=6, bootstrap_replicates=200)
    a, _, sa = run_action_experiment(PUMP, "REPLACE_PUMP", 9191, 6, cfg)
    b, _, sb = run_action_experiment(PUMP, "REPLACE_PUMP", 9191, 6, cfg)
    c, _, _ = run_action_experiment(PUMP, "REPLACE_PUMP", 9090, 6, cfg)
    assert sa == sb
    pd.testing.assert_frame_equal(a, b)
    assert not np.allclose(a["baseline_mean_risk"], c["baseline_mean_risk"])


def test_flagged_combination_decided_on_confirmation_data_only() -> None:
    cfg = ExperimentConfig(screening_episodes=8, confirmation_episodes=12, bootstrap_replicates=200,
                           scenarios=(PUMP,), action_ids=("REPLACE_PUMP",))
    res = run_experiments(cfg, ReliabilityThresholds(), DecisionPolicy())
    row = res.diagnostics.iloc[0]
    assert "SMALL_SAMPLE" in row["confirmation_triggers"] and bool(row["confirmation_run"])
    assert row["evidence_stage"] == "confirmation" and row["seed"] == 9191 and row["n_episodes"] == 12
    assert set(res.per_episode["evidence_stage"]) == {"confirmation"} and len(res.per_episode) == 12
    assert len(res.screening_per_episode) == 8


# ---------------------------------------------------------------------------------------------
# 10-19  decisions
# ---------------------------------------------------------------------------------------------


def test_known_scenario_ranking(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(PUMP))
    assert d["decision"] == "RECOMMENDED" and d["selected_action"] == "COOLANT_COMMAND_100"
    objectives = [r["objective"] for r in d["ranking"]]
    assert d["ranking"][0]["action_id"] == "COOLANT_COMMAND_100" and objectives[0] == pytest.approx(0.12)
    assert d["estimated_risk_reduction"] == pytest.approx(0.15)
    assert d["conservative_lower_bound"] == pytest.approx(0.12)


def test_positive_mean_with_negative_lower_bound_not_recommended(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(PUMP))
    assert status_of(d, "REPLACE_PUMP") == "POSSIBLE_BENEFIT"
    blk = decide(pkg, ScenarioSpec.known(BLOCK))
    # reduced reliability: [0.01, 0.07] is inflated to [-0.02, 0.10]
    assert status_of(blk, "REDUCE_LOAD_050") == "POSSIBLE_BENEFIT"
    assert status_of(blk, "REDUCE_LOAD_065") == "CONDITIONAL_RECOMMENDATION"


def test_harmful_action_rejected(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(BLOCK))
    assert status_of(d, "COOLANT_COMMAND_100") == "REJECTED_HARMFUL"
    assert d["selected_action"] == "CLEAN_EXCHANGER" and d["decision"] == "RECOMMENDED"


def test_robust_maximin_ranking(pkg) -> None:
    d = decide(pkg, ScenarioSpec.robust([BLOCK, PUMP]))
    assert d["selected_action"] == "CLEAN_EXCHANGER" and d["decision"] == "RECOMMENDED"
    assert d["decision_lower_bound"] == pytest.approx(0.015)      # worst case = pump degradation
    assert d["bounds_refer_to_scenario"] == PUMP


def test_helps_one_scenario_harms_another_not_robustly_recommended(pkg) -> None:
    d = decide(pkg, ScenarioSpec.robust([BLOCK, PUMP]))
    cc = next(r for r in d["ranking"] if r["action_id"] == "COOLANT_COMMAND_100")
    assert cc["status"] == "REJECTED_HARMFUL" and BLOCK in cc["harmful_scenarios"]
    assert d["selected_action"] != "COOLANT_COMMAND_100"


def test_no_robust_benefit_means_no_action(pkg) -> None:
    d = decide(pkg, ScenarioSpec.robust([BLOCK, PUMP]), excluded_actions=("CLEAN_EXCHANGER",))
    assert d["decision"] in ("ABSTAIN", "NO_ACTION_SUPPORTED")
    assert d["selected_action"] not in ACTION_IDS
    assert "Scenario conflicts" in d["abstention_reason"]


def test_probability_weighted_ranking(pkg) -> None:
    d = decide(pkg, ScenarioSpec.weighted({BLOCK: 0.6, PUMP: 0.4}, "unit-test operator"))
    assert d["selected_action"] == "CLEAN_EXCHANGER"
    assert d["decision_lower_bound"] == pytest.approx(0.6 * 0.08 + 0.4 * 0.015)
    assert status_of(d, "COOLANT_COMMAND_100") == "REJECTED_HARMFUL"   # harmful where p > 0
    only_pump = decide(pkg, ScenarioSpec.weighted({BLOCK: 0.0, PUMP: 1.0}, "unit-test operator"))
    assert only_pump["selected_action"] == "COOLANT_COMMAND_100"
    assert d["probability_source"] == "unit-test operator"


@pytest.mark.parametrize("probs, match", [
    ({BLOCK: 0.6, PUMP: 0.5}, "sum to"),
    ({BLOCK: -0.1, PUMP: 1.1}, "negative"),
    ({BLOCK: float("nan"), PUMP: 1.0}, "finite"),
    ({"MARS": 0.5, PUMP: 0.5}, "unknown"),
])
def test_probability_validation(probs, match) -> None:
    with pytest.raises(InputValidationError, match=match):
        ScenarioSpec.weighted(probs, "operator")


def test_probabilities_need_a_source() -> None:
    with pytest.raises(InputValidationError, match="probability_source"):
        ScenarioSpec.weighted({BLOCK: 1.0}, " ")


def test_inconclusive_action_handling(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(NORM))
    assert status_of(d, "COOLANT_COMMAND_090") == "INSUFFICIENT_EVIDENCE"
    assert d["decision"] == "ABSTAIN" and d["selected_action"] is None


def test_abstention_behavior(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(BEAR))
    assert d["decision"] == "ABSTAIN" and d["selected_action"] is None
    assert "possible benefit" in d["abstention_reason"]
    assert d["validity_warning"] == VALIDITY_STATEMENT


def test_no_action_baseline_handling(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(OVER))
    assert status_of(d, "REDUCE_LOAD_065") == "NEGLIGIBLE_BENEFIT"
    assert d["decision"] == "NO_ACTION_SUPPORTED" and d["selected_action"] == NO_INTERVENTION
    assert d["no_intervention"]["risk_reduction"] == 0.0
    assert d["no_intervention"]["per_scenario"][OVER]["baseline_mean_risk"] == pytest.approx(0.30)


def test_hard_constraint_rejection(pkg) -> None:
    lim = HardLimit("coolant_pressure", VARIABLE_INDEX["coolant_pressure"].unit, source="unit-test plant standard",
                    rationale="test", maximum=PRESSURE_REF + 0.3)
    d = decide(pkg, ScenarioSpec.known(BLOCK), hard_limits=(lim,))
    assert status_of(d, "CLEAN_EXCHANGER") == "REJECTED_CONSTRAINT"
    assert d["selected_action"] == "REDUCE_LOAD_065" and d["decision"] == "CONDITIONAL_RECOMMENDATION"
    assert d["hard_constraints"]["rejected_actions"] == ["CLEAN_EXCHANGER"]
    assert d["hard_constraints_satisfied"] is True
    # without the limit, nothing is enforced
    assert status_of(decide(pkg, ScenarioSpec.known(BLOCK)), "CLEAN_EXCHANGER") == "RECOMMENDED"


@pytest.mark.parametrize("kw, match", [
    ({"unit": "psi"}, "measured in"),
    ({"source": " "}, "source"),
    ({"maximum": None}, "maximum or a minimum"),
    ({"variable": "warp_core"}, "unknown variable"),
])
def test_hard_limit_validation(kw, match) -> None:
    base = {"variable": "coolant_pressure", "unit": VARIABLE_INDEX["coolant_pressure"].unit, "source": "s",
            "rationale": "r", "maximum": 3.0}
    base.update(kw)
    with pytest.raises(InputValidationError, match=match):
        HardLimit(**base)


def test_model_alarm_warnings(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(BLOCK))
    w = d["model_warnings"]
    assert [x["code"] for x in w] == ["MODEL_PRESSURE_REFERENCE_EXCEEDED"]
    assert w[0]["kind"] == "NEW_EXCEEDANCE" and "not" in w[0]["note"].lower()
    # a model warning is not a hard constraint: the action stays recommended
    assert d["decision"] == "RECOMMENDED"


# ---------------------------------------------------------------------------------------------
# 21-24  costs, utility, Pareto
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("over, match", [
    ({"currency": None}, "unit is not declared"),
    ({"source": ""}, "source"),
    ({"entries": [{"action_id": "TELEPORT", "direct_cost": 1.0}]}, "unknown action"),
    ({"entries": [{"action_id": "CLEAN_EXCHANGER", "direct_cost": -5.0}]}, "negative|>= 0|non-negative"),
    ({"weights": {"direct_cost": 1.0}}, "risk"),
    ({"surprise": 1}, "unknown cost-profile fields"),
])
def test_cost_profile_validation(over, match) -> None:
    with pytest.raises(InputValidationError, match=match):
        cost_profile(**over)


def test_missing_costs_never_produce_financial_optimization(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(BLOCK))
    assert d["cost_optimization_available"] is False and d["utility"] is None
    assert d["cost"]["reason"] == NO_COST_NOTE and d["pareto"]["available"] is False
    text = json.dumps(jsonable(d)).replace(NO_COST_NOTE, "").lower()
    for word in ("saving", "€", "$", "usd", "eur", "currency"):
        assert word not in text


def test_profile_without_weights_gives_pareto_but_no_utility(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(BLOCK), cost_profile=cost_profile())
    assert d["cost_optimization_available"] is False and d["utility"] is None
    assert d["pareto"]["available"] is True and d["selected_action"] == "CLEAN_EXCHANGER"


def test_utility_decomposition(pkg) -> None:
    prof = cost_profile(weights={"risk": 1.0, "direct_cost": 0.05})
    d = decide(pkg, ScenarioSpec.known(BLOCK), cost_profile=prof)
    assert d["cost_optimization_available"] is True
    rows = {r["action_id"]: r for r in d["utility"]}
    assert set(rows) == {"CLEAN_EXCHANGER", "REDUCE_LOAD_065", NO_INTERVENTION}   # eligible + no action
    for r in rows.values():
        assert r["utility"] == pytest.approx(sum(r["terms"].values()))
    ce = rows["CLEAN_EXCHANGER"]
    scale = max(100.0, 400.0)  # CLEAN_EXCHANGER=100, REDUCE_LOAD_065=400
    assert ce["terms"]["risk"] == pytest.approx(0.08)
    assert ce["terms"]["direct_cost"] == pytest.approx(-0.05 * 100 / scale)
    assert rows[NO_INTERVENTION]["utility"] == 0.0
    assert d["selected_action"] == max(rows.values(), key=lambda r: r["utility"])["action_id"]
    assert d["risk_only_selection"] == "CLEAN_EXCHANGER"


def test_utility_can_prefer_no_intervention(pkg) -> None:
    prof = cost_profile(weights={"risk": 1.0, "direct_cost": 10.0})
    d = decide(pkg, ScenarioSpec.known(BLOCK), cost_profile=prof)
    assert d["decision"] == "NO_ACTION_SUPPORTED" and d["selected_action"] == NO_INTERVENTION
    assert d["risk_only_selection"] == "CLEAN_EXCHANGER"


def test_pareto_dominance_detection() -> None:
    a = {"b": 0.10, "c": 5.0}
    b = {"b": 0.05, "c": 6.0}
    c = {"b": 0.12, "c": 9.0}
    assert dominates(a, b, "b", ["c"]) and not dominates(b, a, "b", ["c"]) and not dominates(a, c, "b", ["c"])
    pts = [{"action_id": k, **v} for k, v in {"A": a, "B": b, "C": c}.items()]
    front = {p["action_id"]: p["pareto_optimal"] for p in pareto_front(pts, "b", ["c"])}
    assert front == {"A": True, "B": False, "C": True}


def test_pareto_analysis_with_costs(pkg) -> None:
    d = decide(pkg, ScenarioSpec.known(BLOCK), cost_profile=cost_profile())
    p = d["pareto"]
    assert NO_INTERVENTION in p["pareto_optimal"] and "CLEAN_EXCHANGER" in p["pareto_optimal"]
    assert p["units"]["direct_cost"] == "EUR" and p["units"]["downtime_minutes"] == "min"


# ---------------------------------------------------------------------------------------------
# 25-29  provenance, separation from evaluation, serialisation
# ---------------------------------------------------------------------------------------------


def test_indirect_pathway_recommended_without_direct_edge_claim(pkg) -> None:
    from causaltwin.evaluation.recommendation_validation import causal_pathways
    d = decide(pkg, ScenarioSpec.known(BLOCK))
    assert d["selected_action"] == "CLEAN_EXCHANGER" and d["direct_edge_claimed"] is False
    sup = next(e for e in d["evidence"] if e["evidence_type"].startswith("SUPPLEMENTARY"))
    assert sup["direct_edge_to_failure_risk_claimed"] is False
    assert any("no direct causal edge" in line for line in d["reasoning_trace"])
    # evaluation side: blockage_index reaches failure_risk only through mediators
    paths = causal_pathways().set_index("action_id")
    assert not paths.loc["CLEAN_EXCHANGER", "direct_parent_of_failure_risk"]
    assert paths.loc["CLEAN_EXCHANGER", "directed_path_to_failure_risk"]


def test_evidence_provenance(pkg) -> None:
    d = decide(pkg, ScenarioSpec.robust([BLOCK, PUMP]))
    primary = [e for e in d["evidence"] if e["evidence_type"].startswith("ACTION_LEVEL")]
    assert {e["scenario"] for e in primary} == {BLOCK, PUMP}
    for e in primary:
        row = pkg.row(e["scenario"], "CLEAN_EXCHANGER")
        assert e["seed"] == row["seed"] and e["evidence_stage"] == row["evidence_stage"]
        assert e["n_episodes"] == row["n_episodes"]
        assert e["intervention"].startswith("do(blockage_index")
    assert d["evidence_package"]["run_id"] == "fixture"
    assert d["evidence_package"]["model_specification"] == model_specification_fingerprint()


def _imports(path: Path) -> set[str]:
    mods = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def test_no_ground_truth_imports_in_optimization_modules() -> None:
    files = sorted(OPT_DIR.glob("*.py"))
    assert len(files) >= 13
    for f in files:
        for m in _imports(f):
            assert not m.startswith("causaltwin.evaluation"), f"{f.name} imports {m}"
            assert "ground_truth" not in m, f"{f.name} imports {m}"
        assert "load_ground_truth" not in f.read_text(), f.name


def test_no_evaluation_only_information_in_traces(pkg) -> None:
    for spec in (ScenarioSpec.known(BLOCK), ScenarioSpec.robust(list(SCENARIOS)),
                 ScenarioSpec.weighted({BLOCK: 0.5, PUMP: 0.5}, "operator")):
        text = json.dumps(jsonable(decide(pkg, spec)))
        for token in (*FORBIDDEN_COLUMNS, "reference_mean", "ground_truth", "evaluation_summary"):
            assert token not in text, token


def test_machine_readable_serialization(pkg, tmp_path) -> None:
    d = jsonable(decide(pkg, ScenarioSpec.weighted({BLOCK: 0.6, PUMP: 0.4}, "operator")))
    text = json.dumps(d, allow_nan=False)
    back = json.loads(text)
    for key in ("decision", "selected_action", "reasoning_trace", "validity_warning", "ranking", "policy"):
        assert key in back
    assert back["validity_warning"] == VALIDITY_STATEMENT
    assert isinstance(back["reasoning_trace"], list) and back["reasoning_trace"]
    write_json(d, tmp_path / "d.json")
    assert json.loads((tmp_path / "d.json").read_text())["decision"] == d["decision"]
    assert len(REQUIRED_OUTPUTS) == 13


def test_every_decision_carries_validity_statement(pkg) -> None:
    for s in SCENARIOS:
        d = decide(pkg, ScenarioSpec.known(s))
        assert d["validity_warning"] == VALIDITY_STATEMENT
        assert VALIDITY_STATEMENT in " ".join(d["reasoning_trace"])
        assert "seven" in d["search_scope"].lower() or "7" in d["search_scope"]


# ---------------------------------------------------------------------------------------------
# 30-32  API
# ---------------------------------------------------------------------------------------------


@pytest.fixture()
def api(pkg_dir):
    app.dependency_overrides[get_settings] = lambda: Settings(optimization_package_dir=str(pkg_dir))
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_api_actions(api) -> None:
    body = api.get("/api/v1/optimizer/actions").json()
    assert [a["action_id"] for a in body["actions"]] == list(ACTION_IDS)
    assert body["evidence_package_available"] is True and body["evidence_scenarios"] == list(SCENARIOS)


@pytest.mark.parametrize("body, decision, action", [
    ({"mode": "known", "scenario": BLOCK}, "RECOMMENDED", "CLEAN_EXCHANGER"),
    ({"mode": "robust", "scenarios": [BLOCK, PUMP]}, "RECOMMENDED", "CLEAN_EXCHANGER"),
    ({"mode": "weighted", "probabilities": {BLOCK: 0.6, PUMP: 0.4}, "probability_source": "op"},
     "CONDITIONAL_RECOMMENDATION", "CLEAN_EXCHANGER"),
    ({"mode": "known", "scenario": BEAR}, "ABSTAIN", None),
    ({"mode": "known", "scenario": OVER}, "NO_ACTION_SUPPORTED", NO_INTERVENTION),
])
def test_api_recommend_valid(api, body, decision, action) -> None:
    r = api.post("/api/v1/optimizer/recommend", json=body)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["decision"] == decision and j["selected_action"] == action
    assert j["validity_warning"] == VALIDITY_STATEMENT and j["direct_edge_claimed"] is False
    assert j["reasoning_trace"]


def test_api_recommend_with_limits_and_costs(api) -> None:
    body = {"mode": "known", "scenario": BLOCK,
            "hard_limits": [{"variable": "coolant_pressure", "unit": VARIABLE_INDEX["coolant_pressure"].unit,
                             "maximum": PRESSURE_REF + 0.3, "source": "plant", "rationale": "test"}],
            "cost_profile": {"source": "sheet", "currency": "EUR",
                             "entries": [{"action_id": a, "direct_cost": 10.0} for a in ACTION_IDS],
                             "weights": {"risk": 1.0, "direct_cost": 0.001}}}
    j = api.post("/api/v1/optimizer/recommend", json=body).json()
    assert j["selected_action"] == "REDUCE_LOAD_065" and j["cost_optimization_available"] is True
    assert j["hard_constraints"]["rejected_actions"] == ["CLEAN_EXCHANGER"]


@pytest.mark.parametrize("body", [
    {"mode": "known"},
    {"mode": "robust", "scenarios": []},
    {"mode": "weighted", "probabilities": {BLOCK: 0.6, PUMP: 0.5}, "probability_source": "op"},
    {"mode": "weighted", "probabilities": {BLOCK: 1.0}},
    {"mode": "known", "scenario": "MARS"},
    {"mode": "known", "scenario": BLOCK, "excluded_actions": ["TELEPORT"]},
    {"mode": "known", "scenario": BLOCK, "hard_limits": [{"variable": "coolant_pressure", "unit": "psi",
                                                          "maximum": 3, "source": "s", "rationale": "r"}]},
    {"mode": "known", "scenario": BLOCK, "cost_profile": {"source": "s", "entries": [
        {"action_id": "CLEAN_EXCHANGER", "direct_cost": 5.0}]}},
    {"mode": "teleport", "scenario": BLOCK},
])
def test_api_recommend_invalid(api, body) -> None:
    r = api.post("/api/v1/optimizer/recommend", json=body)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]


def test_api_missing_package_is_503(tmp_path) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(optimization_package_dir=str(tmp_path / "none"))
    try:
        c = TestClient(app)
        r = c.post("/api/v1/optimizer/recommend", json={"mode": "known", "scenario": BLOCK})
        assert r.status_code == 503 and r.json()["type"] == "optimizer_unavailable"
        assert c.get("/api/v1/optimizer/actions").json()["evidence_package_available"] is False
    finally:
        app.dependency_overrides.clear()


def test_existing_endpoints_regression(api) -> None:
    assert api.get("/health").json()["status"] == "ok"
    assert api.get("/api/v1/simulator/scenarios").status_code == 200
    paths = api.get("/openapi.json").json()["paths"]
    for p in ("/health", "/api/v1/simulator/scenarios", "/api/v1/simulator/generate", "/api/v1/simulator/intervene",
              "/api/v1/simulator/compare", "/api/v1/evidence/action-study", "/api/v1/optimizer/recommend",
              "/api/v1/optimizer/actions"):
        assert p in paths
    r = api.post("/api/v1/evidence/action-study",
                 json={"scenario": PUMP, "action_id": "REPLACE_PUMP", "n_episodes": 4, "seed": 5,
                       "bootstrap_replicates": 100})
    assert r.status_code == 200 and r.json()["action_id"] == "REPLACE_PUMP"


def test_robust_trace_states_where_benefit_is_negligible(pkg) -> None:
    d = recommend(pkg, DecisionRequest(ScenarioSpec.robust([BLOCK, PUMP])),
                  DecisionPolicy(materiality_risk_reduction=0.05))
    assert d["decision"] == "CONDITIONAL_RECOMMENDATION" and d["selected_action"] == "CLEAN_EXCHANGER"
    text = " ".join(d["reasoning_trace"])
    assert f"below materiality in ['{PUMP}']" in text and "worst-case benefit is therefore small" in text
    assert "material (>= 0.05) in ['COOLING_BLOCKAGE']" in text


COMMITTED = REPO_ROOT / "docs" / "optimization_artifacts"


@pytest.mark.skipif(not COMMITTED.is_dir(), reason="committed optimization package not present")
def test_committed_package_reproduces_saved_decisions() -> None:
    p = load_optimization_package(COMMITTED)
    saved = {d["request"]: d for d in json.loads((COMMITTED / "recommendations.json").read_text())}
    for s in SCENARIOS:
        d = decide(p, ScenarioSpec.known(s))
        assert d["decision"] == saved[f"known:{s}"]["decision"]
        assert d["selected_action"] == saved[f"known:{s}"]["selected_action"]
    meta = json.loads((COMMITTED / "run_metadata.json").read_text())
    assert "/Users/" not in json.dumps(meta)
    assert {meta["seeds"]["screening"], meta["seeds"]["confirmation"]}.isdisjoint({7001, 2026, 3030, 5050, 6060, 4040})


def test_api_exposes_per_action_cells_and_all_warnings(api) -> None:
    j = api.post("/api/v1/optimizer/recommend", json={"mode": "robust", "scenarios": [BLOCK, PUMP]}).json()
    assert set(j["action_cells"]) == set(ACTION_IDS)
    cell = j["action_cells"]["COOLANT_COMMAND_100"]
    assert {c["scenario"] for c in cell} == {BLOCK, PUMP}
    assert {"reliability", "reliability_flags", "n_episodes", "seed", "evidence_stage", "decision_lower"} <= set(cell[0])
    assert j["alternatives"][0]["action_id"] == j["selected_action"]
    k = api.post("/api/v1/optimizer/recommend", json={"mode": "known", "scenario": BLOCK}).json()
    assert [w["code"] for w in k["all_model_warnings"]] == ["MODEL_PRESSURE_REFERENCE_EXCEEDED"]
