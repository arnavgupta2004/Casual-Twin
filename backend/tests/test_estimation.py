"""Phase 3: interventional evidence engine.

Covers pairing, pulse semantics, paired inference and bootstrap, action
templates, candidate audit (incl. leakage checks), association-vs-intervention
output, serialization, separation from the ground truth, and the two known
scientific examples (cooling controller; common cause).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from causaltwin.estimation.action_catalog import ACTIONS, get_action, validate_catalog
from causaltwin.estimation.association_analysis import (
    association_vs_intervention,
    observational_frame,
)
from causaltwin.estimation.config import (
    RESPONSE_VARIABLES,
    SOURCE_VARIABLES,
    ActionStudyConfig,
    AssociationConfig,
    CalibrationConfig,
    InferenceConfig,
    PulseStudyConfig,
)
from causaltwin.estimation.edge_audit import (
    INCONCLUSIVE,
    MISALIGNED,
    NOT_DETECTED,
    SCENARIO_DEPENDENT,
    SUPPORTED,
    audit_candidates,
    candidate_tests,
    classify,
    load_candidates,
)
from causaltwin.estimation.effect_estimators import (
    action_effects_table,
    pulse_response_table,
    response_status,
    scenario_heterogeneity,
)
from causaltwin.estimation.response_studies import (
    PairingError,
    check_pairing,
    pulse_interventions,
    run_action_study,
    run_pulse_study,
)
from causaltwin.estimation.serialization import write_csv, write_json
from causaltwin.estimation.uncertainty import (
    bh_adjust,
    bootstrap_indices,
    bootstrap_mean_ci,
    paired_summaries,
    paired_summary,
    relative_reduction,
)
from causaltwin.simulator.digital_twin import DigitalTwin
from causaltwin.simulator.do_operator import Intervention, InterventionError
from causaltwin.simulator.episodes import build_batch

REPO = Path(__file__).resolve().parents[2]
ESTIMATION_DIR = REPO / "backend" / "causaltwin" / "estimation"
PHASE2 = REPO / "docs" / "discovery_artifacts" / "benchmark_seed42_e50"
SCEN = ("NORMAL_OPERATION", "COOLING_BLOCKAGE")
INF = InferenceConfig(bootstrap_replicates=200)


@pytest.fixture(scope="module")
def pulse_cfg() -> PulseStudyConfig:
    return PulseStudyConfig(episodes_per_scenario=8, scenarios=SCEN,
                            calibration=CalibrationConfig(episodes_per_scenario=6))


@pytest.fixture(scope="module")
def pulse(pulse_cfg):
    return run_pulse_study(pulse_cfg)


@pytest.fixture(scope="module")
def table(pulse):
    return pulse_response_table(pulse, INF)


def cell(table, source, target, h, scenario="NORMAL_OPERATION", view="latent"):
    r = table[(table.view == view) & (table.scenario == scenario) & (table.source == source)
              & (table.target == target) & (table.horizon == h)]
    assert len(r) == 1
    return r.iloc[0]


# ---------------------------------------------------------------- 1-6: pulse semantics


def test_paired_episode_identity_across_arms(pulse, pulse_cfg) -> None:
    assert pulse.pairing_max_pre_onset_diff == 0.0
    batch = build_batch("NORMAL_OPERATION", 4, pulse_cfg.seed)
    lo, hi = pulse_interventions("operating_load", 0.5, 0.8, 360, 1)
    a, b = DigitalTwin().simulate(batch, (lo,)), DigitalTwin().simulate(batch, (hi,))
    assert check_pairing(a, b, 360) == 0.0
    other = DigitalTwin().simulate(build_batch("NORMAL_OPERATION", 4, pulse_cfg.seed + 1), (hi,))
    with pytest.raises(PairingError):
        check_pairing(a, other, 360)


def test_pulse_estimates_are_reproducible(pulse_cfg, table) -> None:
    again = pulse_response_table(run_pulse_study(pulse_cfg), INF)
    pd.testing.assert_frame_equal(table, again)


def test_pulse_lasts_exactly_one_step() -> None:
    lo, hi = pulse_interventions("coolant_command", 0.4, 0.9, 360, 1)
    assert lo.active_mask(720).sum() == 1 and hi.active_mask(720)[360]
    batch = build_batch("NORMAL_OPERATION", 3, 5)
    r = DigitalTwin().simulate(batch, (hi,))
    assert np.all(r.latent["coolant_command"][360] == 0.9)
    assert not np.all(r.latent["coolant_command"][361] == 0.9)  # controller resumes


def test_horizon_indexing_matches_direct_simulation(pulse, pulse_cfg) -> None:
    levels = pulse.levels.set_index(["scenario", "variable"])
    low = float(levels.loc[("NORMAL_OPERATION", "blockage_index"), "low"])
    batch = build_batch("NORMAL_OPERATION", pulse_cfg.episodes_per_scenario, pulse_cfg.seed)
    iv, _ = pulse_interventions("blockage_index", low, 0.5, pulse_cfg.onset, 1)
    direct = DigitalTwin().simulate(batch, (iv,)).latent["outlet_temperature"]
    xi, yi = pulse_cfg.sources.index("blockage_index"), pulse_cfg.responses.index("outlet_temperature")
    for k, h in enumerate(pulse_cfg.horizons):
        np.testing.assert_array_equal(pulse.arms["latent"]["low"][0, xi, yi, k], direct[pulse_cfg.onset + h])


def test_response_and_source_variable_selection() -> None:
    assert len(SOURCE_VARIABLES) == 14 and "failure_risk" not in SOURCE_VARIABLES
    assert RESPONSE_VARIABLES == (*SOURCE_VARIABLES, "failure_risk")
    assert "failure_event" not in RESPONSE_VARIABLES
    with pytest.raises(ValueError):
        PulseStudyConfig(sources=("failure_risk",))
    with pytest.raises(ValueError):
        PulseStudyConfig(seed=7001)  # equal to the calibration seed


def test_treatment_contrast_sign_is_high_minus_low(table) -> None:
    r = cell(table, "operating_load", "operating_load", 0)
    assert r.is_imposed_contrast and r.effect_mean == pytest.approx(r.high_level - r.low_level)
    assert r.effect_mean > 0
    assert cell(table, "operating_load", "heat_generation", 0).effect_mean > 0


# ---------------------------------------------------------------- 7-10: inference


def test_paired_standard_error_is_correct() -> None:
    rng = np.random.default_rng(1)
    base = rng.normal(5, 3, 40)
    treat = base + 0.5 + rng.normal(0, 0.2, 40)
    d = treat - base
    s = paired_summary(d)
    assert s.se == pytest.approx(d.std(ddof=1) / np.sqrt(40))
    unpaired_se = np.sqrt(base.var(ddof=1) / 40 + treat.var(ddof=1) / 40)
    assert s.se < unpaired_se / 5  # pairing removes the shared variation
    v = paired_summaries(np.vstack([d, d * 2]))
    assert v["se"][1] == pytest.approx(2 * s.se) and v["ci_low"][0] == pytest.approx(s.ci_low)


def test_paired_bootstrap_resamples_whole_episodes_in_both_arms() -> None:
    rng = np.random.default_rng(2)
    a, b = rng.normal(size=25), rng.normal(size=25)
    idx = bootstrap_indices(25, 300, seed=9)
    assert idx.shape == (300, 25)
    lo, hi, _ = bootstrap_mean_ci(b - a, idx)
    means = b[idx].mean(axis=1) - a[idx].mean(axis=1)  # same episodes drawn for both arms
    assert lo[0] == pytest.approx(np.percentile(means, 2.5))
    assert hi[0] == pytest.approx(np.percentile(means, 97.5))


def test_bootstrap_is_reproducible_and_seed_dependent() -> None:
    d = np.random.default_rng(3).normal(size=(4, 30))
    r1 = bootstrap_mean_ci(d, bootstrap_indices(30, 500, 11))
    r2 = bootstrap_mean_ci(d, bootstrap_indices(30, 500, 11))
    r3 = bootstrap_mean_ci(d, bootstrap_indices(30, 500, 12))
    np.testing.assert_array_equal(r1[0], r2[0])
    assert not np.array_equal(r1[0], r3[0])


def test_confidence_intervals_contain_estimate_and_have_nominal_coverage() -> None:
    rng = np.random.default_rng(4)
    hits = 0
    for _ in range(600):
        s = paired_summary(rng.normal(1.0, 2.0, 30))
        assert s.ci_low <= s.mean <= s.ci_high
        hits += s.ci_low <= 1.0 <= s.ci_high
    assert 0.92 <= hits / 600 <= 0.98
    z = paired_summary(np.zeros(10))
    assert z.exact_zero and z.p_value == 1.0 and z.ci_low == z.ci_high == 0.0
    c = paired_summary(np.full(10, 0.3))
    assert c.p_value == 0.0 and c.ci_width == 0.0
    assert relative_reduction(0.0, 0.1) is None and relative_reduction(0.2, 0.05) == pytest.approx(0.25)
    q = bh_adjust(np.array([0.01, 0.04, np.nan, 0.03]))
    assert np.isnan(q[2]) and np.all(q[[0, 1, 3]] >= [0.01, 0.04, 0.03])


# ---------------------------------------------------------------- 11, 18, 19: actions


@pytest.fixture(scope="module")
def action_runs():
    cfg = ActionStudyConfig(episodes_per_scenario=6)
    return [run_action_study(s, a, cfg) for s in SCEN for a in ("CLEAN_EXCHANGER", "COOLANT_COMMAND_100")]


def test_scenario_specific_action_effects(action_runs) -> None:
    eff, per_ep = action_effects_table(action_runs, INF, (360, 720))
    for run in action_runs:
        row = eff[(eff.scenario == run.scenario) & (eff.action_id == run.action.action_id)].iloc[0]
        d = run.per_episode["baseline_mean_risk"] - run.per_episode["intervened_mean_risk"]
        assert row.absolute_risk_reduction == pytest.approx(d.mean())
        assert row.n_episodes == 6
    pooled = eff[(eff.scenario == "POOLED") & (eff.action_id == "CLEAN_EXCHANGER")].iloc[0]
    assert pooled.n_episodes == 12
    het = scenario_heterogeneity(eff)
    assert set(het.columns) >= {"n_scenarios_helps", "n_scenarios_harms", "worst_case_scenario", "sign_consistent"}
    assert len(per_ep) == 24


def test_failure_risk_stays_a_probability(action_runs) -> None:
    for r in action_runs:
        for col in ("baseline_mean_risk", "intervened_mean_risk"):
            assert r.per_episode[col].between(0, 1).all()
        assert r.pairing_max_pre_onset_diff == 0.0


def test_action_template_values() -> None:
    expected = {"CLEAN_EXCHANGER": ("blockage_index", 0.03), "REPLACE_PUMP": ("pump_efficiency", 0.95),
                "REPLACE_BEARING": ("bearing_wear", 0.05), "REDUCE_LOAD_065": ("operating_load", 0.65),
                "REDUCE_LOAD_050": ("operating_load", 0.50), "COOLANT_COMMAND_090": ("coolant_command", 0.90),
                "COOLANT_COMMAND_100": ("coolant_command", 1.00)}
    assert {a.action_id: (a.variable, a.value) for a in ACTIONS} == expected
    iv = get_action("REPLACE_PUMP").intervention(360)
    assert (iv.start_step, iv.end_step) == (360, None)
    assert "NOT a change of the controller's setpoint" in get_action("COOLANT_COMMAND_090").semantics
    with pytest.raises(KeyError):
        get_action("FIX_EVERYTHING")


def test_intervention_levels_respect_physical_ranges(pulse) -> None:
    validate_catalog()
    src = pulse.levels[pulse.levels.is_source]
    assert ((src.low >= src.valid_min) & (src.high <= src.valid_max) & (src.low < src.high)).all()
    assert set(src.calibration_seed) == {7001}
    with pytest.raises(InterventionError):
        DigitalTwin().simulate(build_batch("NORMAL_OPERATION", 1, 0), (Intervention("blockage_index", 1.5, 360, 361),))


# ---------------------------------------------------------------- 12-13: separation


def estimation_modules() -> list[Path]:
    files = sorted(ESTIMATION_DIR.glob("*.py"))
    assert len(files) >= 9
    return files


@pytest.mark.parametrize("path", estimation_modules(), ids=lambda p: p.name)
def test_estimation_never_imports_ground_truth(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    forbidden = ("causaltwin.evaluation", "causaltwin.simulator.graph", "causaltwin.simulator.structural_equations")
    for node in ast.walk(tree):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
            [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
        for n in names:
            assert not n.startswith(forbidden), f"{path.name} imports {n}"
    idents = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
             {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not idents & {"descendants", "downstream_changes", "is_ground_truth_descendant", "MECHANISMS",
                         "ground_truth_document", "induced_reference"}
    assert "ground_truth_dag" not in path.read_text(encoding="utf-8")


def test_candidate_selection_cannot_see_ground_truth(tmp_path, monkeypatch) -> None:
    opened: list[str] = []
    real = pd.read_csv

    def spy(path, *a, **k):
        opened.append(Path(path).name)
        return real(path, *a, **k)

    monkeypatch.setattr(pd, "read_csv", spy)
    base = load_candidates(PHASE2)
    assert set(opened) == {"discovered_edges.csv", "edge_stability.csv"}
    # scramble the evaluation columns of a copy: candidates must not change
    for name in ("discovered_edges.csv", "edge_stability.csv"):
        (tmp_path / name).write_bytes((PHASE2 / name).read_bytes())
    stab = real(tmp_path / "edge_stability.csv")
    stab["in_ground_truth"] = ~stab["in_ground_truth"].astype(bool)
    stab["true_direction"] = "reverse"
    stab.to_csv(tmp_path / "edge_stability.csv", index=False)
    pd.testing.assert_frame_equal(base, load_candidates(tmp_path, scenario_graph_dir=PHASE2 / "scenario_graphs"))
    assert not any("ground_truth" in c or c.startswith(("reference", "true_")) for c in base.columns)


def test_scenario_votes_count_reproducing_graphs_only(tmp_path) -> None:
    base = load_candidates(PHASE2, scenario_graph_dir=tmp_path / "missing")
    assert base.scenario_vote_count.isna().all() and not base.scenario_votes_available.any()
    known = base[base.pooled_discovery].iloc[0]
    edge = {"source": known.pooled_source, "target": known.pooled_target, "lag": int(known.original_lag)}
    new = {"source": "ambient_temperature", "target": "failure_risk_never_a_candidate", "lag": 1}
    for name, edges, ok in (("A", [edge, new], True), ("B", [edge], True), ("C", [edge, new], False)):
        write_json({"scenario": name, "reproduces_phase2_metrics": ok, "graph": {"edges": edges}},
                   tmp_path / f"{name}.json")
    votes = load_candidates(PHASE2, scenario_graph_dir=tmp_path)
    assert votes.scenario_votes_available.all()
    row = votes[votes.candidate_id == known.candidate_id].iloc[0]
    assert row.scenario_vote_count == 2 and row.scenarios_discovered == "A;B"  # C did not reproduce
    added = votes[votes.node_b == "failure_risk_never_a_candidate"]
    assert len(added) == 1 and added.iloc[0].priority == "low (per-scenario only)"
    assert len(votes) == len(base) + 1 and (votes.scenario_vote_count >= 0).all()


# ---------------------------------------------------------------- 14-16: audit


def test_total_influence_is_not_labelled_direct(table) -> None:
    from causaltwin.evaluation.intervention_validation import (
        INDIRECT_ONLY,
        annotate_audit,
        reference_relation,
    )

    cands = load_candidates(PHASE2)
    audit, _ = audit_candidates(cands, table, "latent", INF)
    assert "total_influence_supported" in audit.columns
    assert not {"direct_edge_confirmed_by_reference", "indirect_path_confirmed_by_reference"} & set(audit.columns)
    annotated = annotate_audit(audit)
    assert {"direct_edge_confirmed_by_reference", "indirect_path_confirmed_by_reference"} <= set(annotated.columns)
    assert not (annotated.direct_edge_confirmed_by_reference & annotated.indirect_path_confirmed_by_reference).any()
    # coolant_command reaches outlet_temperature only through effective_coolant_flow
    assert reference_relation("coolant_command", "outlet_temperature", 0, 0) == INDIRECT_ONLY
    assert cell(table, "coolant_command", "outlet_temperature", 0).response_status == "DETECTED"


def test_unoriented_candidates_are_tested_both_ways() -> None:
    cands = load_candidates(PHASE2)
    tests = candidate_tests(cands)
    oo = cands[(cands.original_orientation == "o-o") & (cands.original_lag == 0)].iloc[0]
    t = tests[tests.candidate_id == oo.candidate_id]
    assert len(t) == 2 and set(t.orientation_role) == {"unresolved"}
    assert {(r.tested_source, r.tested_target) for r in t.itertuples()} == {(oo.node_a, oo.node_b), (oo.node_b, oo.node_a)}
    lag1 = tests[tests.original_lag == 1]
    assert (lag1.tested_horizon == 1).all() and lag1.candidate_id.is_unique


def _prof(rows):
    return pd.DataFrame(rows, columns=["scenario", "horizon", "response_status", "effect_mean",
                                       "standardized_effect", "q_value"])


def test_classification_rules_including_inconclusive() -> None:
    det = lambda s, h, m=1.0: (s, h, "DETECTED", m, m, 0.001)
    neg = lambda s, h: (s, h, "NEGLIGIBLE", 0.0, 0.001, 0.5)
    inc = lambda s, h: (s, h, "INCONCLUSIVE", 0.5, 0.5, 0.3)
    assert classify(_prof([det("A", 0), det("B", 0)]), 0)[0] == SUPPORTED
    assert classify(_prof([det("A", 0), det("B", 0, -1.0)]), 0)[0] == SCENARIO_DEPENDENT
    assert classify(_prof([det("A", 0), neg("B", 0)]), 0)[0] == SCENARIO_DEPENDENT
    assert classify(_prof([neg("A", 0), neg("B", 0), det("A", 5)]), 0)[0] == MISALIGNED
    assert classify(_prof([neg("A", 0), ("B", 0, "EXACT_ZERO", 0.0, 0.0, 1.0)]), 0)[0] == NOT_DETECTED
    assert classify(_prof([neg("A", 0), inc("B", 0)]), 0)[0] == INCONCLUSIVE
    # status rules: significant but tiny is not DETECTED; wide CI is INCONCLUSIVE
    assert response_status(0.001, 0.005, 0.004, 0.006, False, 0.05, 0.02) == "NEGLIGIBLE"
    assert response_status(0.3, 0.05, -0.2, 0.3, False, 0.05, 0.02) == "INCONCLUSIVE"
    assert response_status(1.0, 0.0, 0.0, 0.0, True, 0.05, 0.02) == "EXACT_ZERO"


# ---------------------------------------------------------------- 17, 20


def test_correlation_vs_intervention_output(table, pulse) -> None:
    cfg = AssociationConfig(episodes_per_scenario=4, sustained_episodes_per_scenario=6)
    obs = observational_frame(SCEN, cfg)
    out = association_vs_intervention(obs, table, pulse.levels, [("coolant_command", "outlet_temperature")], cfg, INF)
    assert {"observational_spearman", "observational_pearson", "effect_mean", "ci95_low", "interpretation",
            "effect_type"} <= set(out.columns)
    s = out[(out.scenario == "POOLED") & (out.source == "coolant_command")
            & (out.effect_type == "sustained_total_response_per_unit")].iloc[0]
    assert s.observational_spearman > 0.9 and s.effect_mean < 0 and s.ci95_high < 0
    assert "OPPOSITE" in s.interpretation
    assert set(out.effect_type) == {"pulse_total_response", "sustained_total_response_per_unit"}


def test_json_and_csv_serialization(tmp_path) -> None:
    p = write_json({"a": np.float64(np.nan), "b": np.int64(3), "c": [np.inf, 1.5], "d": np.bool_(True)},
                   tmp_path / "x.json")
    assert json.loads(p.read_text()) == {"a": None, "b": 3, "c": [None, 1.5], "d": True}
    frame = pd.DataFrame({"x": [1.0, np.nan], "y": ["a", "b"]})
    back = pd.read_csv(write_csv(frame, tmp_path / "x.csv"))
    pd.testing.assert_frame_equal(frame, back)


# ---------------------------------------------------------------- scientific examples


def test_A_cooling_controller(table) -> None:
    """Command pulse cools the machine via flow; an outlet pulse moves the command one step later."""
    for h in (0, 1, 2):
        r = cell(table, "coolant_command", "outlet_temperature", h)
        assert r.response_status == "DETECTED" and r.effect_mean < 0
    same = cell(table, "outlet_temperature", "coolant_command", 0)
    assert same.exact_zero  # the controller reads the previous step's temperature
    nxt = cell(table, "outlet_temperature", "coolant_command", 1)
    assert nxt.response_status == "DETECTED" and nxt.effect_mean > 0
    assert (table["effect_type"] == "total_interventional_response").all()
    assert "direct" not in set(table.columns) and "direct_effect" not in set(table.columns)


def test_B_common_cause_vibration_bearing_temperature(table, pulse) -> None:
    for s, t in (("vibration", "bearing_temperature"), ("bearing_temperature", "vibration")):
        rows = table[(table.source == s) & (table.target == t)]
        assert rows.exact_zero.all() and (rows.effect_mean == 0).all()
    cfg = AssociationConfig(episodes_per_scenario=4, sustained_episodes_per_scenario=6)
    out = association_vs_intervention(observational_frame(SCEN, cfg), table, pulse.levels,
                                      [("vibration", "bearing_temperature")], cfg, INF)
    pooled = out[(out.scenario == "POOLED") & (out.effect_type == "sustained_total_response_per_unit")]
    assert (pooled.observational_spearman > 0.3).all() and pooled.exact_zero.all()
    assert pooled.interpretation.str.contains("exactly 0").all()


def test_non_descendants_are_exactly_unchanged(table) -> None:
    from causaltwin.evaluation.intervention_validation import (
        reachability_confusion,
        tensor_reachability_check,
    )

    for view in ("latent", "observed"):
        c = reachability_confusion(tensor_reachability_check(table, view))
        assert c["no_path_but_nonzero"] == 0 and c["detected_without_path"] == 0
        assert c["path_and_nonzero"] > 0


def test_original_simulator_behaviour_is_unchanged() -> None:
    from causaltwin.data.generator import generate_scenario

    sample = pd.read_csv(REPO / "data" / "samples" / "sample_telemetry.csv")
    s = sample[sample.scenario == "COOLING_BLOCKAGE"].reset_index(drop=True)
    regen = generate_scenario("COOLING_BLOCKAGE", 2, seed=42, n_steps=720).reset_index(drop=True)
    cols = [c for c in s.columns if c in regen.columns and c not in ("episode_id", "scenario")]
    np.testing.assert_allclose(s[cols].to_numpy(float), regen[cols].to_numpy(float), rtol=1e-5, atol=1e-4)  # sample CSV is rounded


def test_action_study_endpoint() -> None:
    from app.main import app
    from fastapi.testclient import TestClient

    c = TestClient(app)
    body = c.post("/api/v1/evidence/action-study",
                  json={"scenario": "NORMAL_OPERATION", "action_id": "CLEAN_EXCHANGER", "n_episodes": 5,
                        "bootstrap_replicates": 200}).json()
    assert body["absolute_risk_reduction"] == pytest.approx(body["baseline_risk"] - body["intervened_risk"])
    assert "Synthetic-model" in body["validity_warning"] and body["ci95_low"] <= body["ci95_high"]
    assert c.post("/api/v1/evidence/action-study", json={"scenario": "NORMAL_OPERATION",
                                                         "action_id": "NOPE"}).status_code == 422
    assert c.post("/api/v1/evidence/action-study", json={"scenario": "NORMAL_OPERATION", "action_id": "REPLACE_PUMP",
                                                         "n_episodes": 100000}).status_code == 413
