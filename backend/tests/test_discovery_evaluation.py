"""Evaluation metrics, ground-truth construction, stability and serialization."""

from __future__ import annotations

import json

import numpy as np
import pytest

from causaltwin.discovery.config import DISCOVERY_VARIABLES
from causaltwin.discovery.result_schemas import EdgeType, StaticEdge, StaticGraph, TimeSeriesEdge, TimeSeriesGraph
from causaltwin.discovery.serialization import graph_from_dict, graph_to_dict, result_to_dict, save_result
from causaltwin.evaluation.bootstrap import (
    annotate_stability_with_truth,
    edge_stability,
    episode_resamples,
    stability_matrix,
)
from causaltwin.evaluation.graph_metrics import evaluate_time_series, evaluate_two_slice, prf
from causaltwin.evaluation.ground_truth import (
    EXPECTED_TWO_SLICE,
    ReferenceGraph,
    induced_reference,
    load_ground_truth_document,
    two_slice_block,
    two_slice_reference,
)
from causaltwin.evaluation.orientation_metrics import summarise_orientations

V = ("a", "b", "c", "d")
# toy truth: a -> b, b -> c (lag 0); a[t-1] -> a, b[t-1] -> d (lag 1)
REF = ReferenceGraph(V, frozenset({("a", "b"), ("b", "c")}), {1: frozenset({("a", "a"), ("b", "d")})})


def E(s: str, t: str, lag: int, kind: EdgeType = EdgeType.DIRECTED, mark: str = "-->") -> TimeSeriesEdge:
    return TimeSeriesEdge(s, t, lag, kind, mark)


def G(*edges: TimeSeriesEdge, tau_max: int = 1) -> TimeSeriesGraph:
    return TimeSeriesGraph(V, 0, tau_max, tuple(edges))


# ---------- ground truth ----------

def test_induced_reference_has_19_contemporaneous_and_11_lagged_edges() -> None:
    ref = induced_reference()
    assert len(ref.contemporaneous) == 19
    assert sum(len(v) for v in ref.lagged.values()) == 11 and set(ref.lagged) == {1}
    assert all("failure" not in s and "failure" not in t for s, t in ref.contemporaneous)


def test_induced_reference_matches_the_committed_json() -> None:
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "data" / "metadata" / "ground_truth_dag.json"
    assert induced_reference(document=load_ground_truth_document(path)) == induced_reference()


def test_removed_outcomes_are_sinks_so_no_confounding_is_introduced() -> None:
    doc = load_ground_truth_document()
    for e in doc["contemporaneous_edges"] + doc["lagged_edges"]:
        if e["source"] in ("failure_risk", "failure_event"):
            assert e["target"] in ("failure_risk", "failure_event")


def test_two_slice_reference_has_49_edges_in_three_blocks() -> None:
    ref = induced_reference()
    ts = two_slice_reference(ref)
    assert len(ts) == EXPECTED_TWO_SLICE == 49
    blocks = [two_slice_block(a, b) for a, b in ts]
    assert blocks.count("previous_slice") == 19
    assert blocks.count("current_slice") == 19
    assert blocks.count("cross_slice") == 11
    # every cross-slice edge points forward in time
    assert all(a.endswith("[t-1]") and b.endswith("[t]") for a, b in ts if two_slice_block(a, b) == "cross_slice")
    # and maps back to the Phase 1 lagged edges
    back = {(a[:-5], b[:-3]) for a, b in ts if two_slice_block(a, b) == "cross_slice"}
    assert back == set(ref.edges_at_lag(1))


# ---------- contemporaneous skeleton & orientation ----------

def test_perfect_graph_scores_perfectly() -> None:
    ev = evaluate_time_series(G(E("a", "b", 0), E("b", "c", 0), E("a", "a", 1), E("b", "d", 1)), REF)
    c, l1 = ev["contemporaneous"], ev["lagged_by_lag"][0]
    assert (c["tp"], c["fp"], c["fn"], c["precision"], c["recall"], c["f1"]) == (2, 0, 0, 1.0, 1.0, 1.0)
    assert c["orientation_accuracy"] == 1.0 and c["orientation_coverage"] == 1.0
    assert (l1["tp"], l1["fp"], l1["fn"]) == (2, 0, 0)
    assert ev["shd"] == 0


def test_skeleton_metrics_ignore_orientation() -> None:
    ev = evaluate_time_series(G(E("b", "a", 0), E("c", "d", 0)), REF)  # reversed TP + one FP
    c = ev["contemporaneous"]
    assert (c["tp"], c["fp"], c["fn"]) == (1, 1, 1)
    assert c["precision"] == 0.5 and c["recall"] == 0.5 and c["f1"] == 0.5
    assert c["skeleton_errors"] == 2


def test_directed_orientation_metrics() -> None:
    ev = evaluate_time_series(G(E("a", "b", 0), E("c", "b", 0)), REF)
    c = ev["contemporaneous"]
    assert c["oriented_correct"] == 1 and c["oriented_reversed"] == 1
    assert c["orientation_accuracy"] == 0.5 and c["orientation_coverage"] == 1.0


def test_unresolved_edges_are_not_wrong_orientations() -> None:
    ev = evaluate_time_series(
        G(E("a", "b", 0, EdgeType.UNORIENTED, "o-o"), E("b", "c", 0, EdgeType.CONFLICTING, "x-x")), REF)
    c = ev["contemporaneous"]
    assert c["tp"] == 2 and c["oriented_reversed"] == 0
    assert c["unoriented"] == 1 and c["conflicting"] == 1 and c["unresolved"] == 2
    assert c["orientation_accuracy"] is None  # nothing oriented: undefined, not 0
    assert c["orientation_coverage"] == 0.0
    # SHD (CPDAG convention) still counts the unresolved TP edges plus two missed lagged links
    assert ev["shd"] == 2 + 2


def test_false_positive_edges_are_counted() -> None:
    ev = evaluate_time_series(G(E("a", "b", 0), E("b", "c", 0), E("a", "d", 0, EdgeType.UNORIENTED, "o-o"),
                                E("a", "a", 1), E("b", "d", 1), E("c", "a", 1), E("d", "d", 1)), REF)
    c, l1 = ev["contemporaneous"], ev["lagged_by_lag"][0]
    assert c["fp"] == 1 and c["precision"] == pytest.approx(2 / 3)
    assert l1["fp"] == 2 and l1["fp_cross"] == 1 and l1["fp_autoregressive"] == 1
    assert l1["precision"] == 0.5 and l1["recall"] == 1.0
    assert ev["shd"] == 1 + 2


def test_lagged_metrics_per_lag_and_beyond_true_max_lag() -> None:
    ev = evaluate_time_series(G(E("a", "a", 1), E("a", "a", 2), E("b", "d", 2), tau_max=2), REF)
    l1, l2 = ev["lagged_by_lag"]
    assert (l1["tp"], l1["fp"], l1["fn"]) == (1, 0, 1)
    assert l1["recall"] == 0.5 and l1["autoregressive_found"] == 1 and l1["cross_found"] == 0
    assert (l2["n_true"], l2["tp"], l2["fp"], l2["fn"]) == (0, 0, 2, 0)
    assert l2["precision"] == 0.0 and l2["recall"] is None
    assert l1["directed_errors"] == 1 and l2["directed_errors"] == 2


def test_empty_graph() -> None:
    ev = evaluate_time_series(G(), REF)
    assert ev["contemporaneous"]["precision"] is None and ev["contemporaneous"]["recall"] == 0.0
    assert ev["shd"] == 4


def test_prf_edge_cases() -> None:
    assert prf(0, 0, 0) == {"precision": None, "recall": None, "f1": None}
    assert prf(0, 3, 2)["f1"] == 0.0


def test_orientation_summary_rejects_unknown_status() -> None:
    with pytest.raises(ValueError):
        summarise_orientations(["sideways"])


def test_two_slice_evaluation_blocks_and_orientation() -> None:
    ref = induced_reference()
    truth = sorted(two_slice_reference(ref))
    prev_edge = next(e for e in truth if two_slice_block(*e) == "previous_slice")
    cross_edge = next(e for e in truth if two_slice_block(*e) == "cross_slice")
    graph = StaticGraph(
        tuple(f"{v}[t-1]" for v in DISCOVERY_VARIABLES) + tuple(f"{v}[t]" for v in DISCOVERY_VARIABLES),
        (StaticEdge(prev_edge[0], prev_edge[1], EdgeType.DIRECTED, "-->"),
         StaticEdge(cross_edge[1], cross_edge[0], EdgeType.DIRECTED, "-->"),  # backwards in time
         StaticEdge("vibration[t]", "ambient_temperature[t]", EdgeType.UNORIENTED, "---")),
    )
    ev = evaluate_two_slice(graph, ref)
    assert ev["all"]["n_true"] == 49 and ev["all"]["tp"] == 2 and ev["all"]["fp"] == 1
    assert ev["previous_slice"]["oriented_correct"] == 1
    assert ev["cross_slice"]["oriented_reversed"] == 1
    assert ev["current_slice"]["fp"] == 1
    assert ev["shd"] == 1 + 47 + 1


# ---------- stability ----------

def test_episode_resamples_are_stratified_and_reproducible() -> None:
    scenarios = ["A"] * 10 + ["B"] * 6
    r1 = episode_resamples(scenarios, 5, fraction=0.5, seed=3)
    r2 = episode_resamples(scenarios, 5, fraction=0.5, seed=3)
    assert all(np.array_equal(x, y) for x, y in zip(r1, r2, strict=True))
    for idx in r1:
        assert len(idx) == 8 and len(set(idx)) == 8  # without replacement
        assert sum(i < 10 for i in idx) == 5 and sum(i >= 10 for i in idx) == 3
    boot = episode_resamples(scenarios, 20, scheme="bootstrap", seed=1)
    assert all(len(b) == 16 for b in boot)
    assert any(len(set(b)) < 16 for b in boot)  # with replacement


def test_edge_stability_frequencies() -> None:
    graphs = [
        G(E("a", "b", 0), E("a", "a", 1)),
        G(E("b", "a", 0), E("a", "a", 1)),
        G(E("a", "b", 0, EdgeType.UNORIENTED, "o-o"), E("a", "a", 1), E("c", "d", 0, EdgeType.UNORIENTED, "o-o")),
        G(E("a", "b", 0), E("a", "a", 1)),
        G(E("a", "a", 1)),
    ]
    table = edge_stability(graphs)
    ab = table[(table.source == "a") & (table.target == "b") & (table.lag == 0)].iloc[0]
    assert ab.adjacency_frequency == 0.8 and ab.forward_frequency == 0.4
    assert ab.backward_frequency == 0.2 and ab.unoriented_frequency == 0.2
    assert ab.stability_class == "stable"
    aa = table[(table.lag == 1)].iloc[0]
    assert aa.adjacency_frequency == 1.0
    cd = table[(table.source == "c")].iloc[0]
    assert cd.stability_class == "unstable"
    ann = annotate_stability_with_truth(table, {("a", "b")}, {1: {("a", "a")}})
    assert ann.loc[ann.source == "c", "in_ground_truth"].item() is False or not ann.loc[ann.source == "c", "in_ground_truth"].item()
    assert ann.loc[(ann.source == "a") & (ann.lag == 0), "true_direction"].item() == "forward"
    m = stability_matrix(table, V, 0)
    assert m.loc["a", "b"] == m.loc["b", "a"] == 0.8


# ---------- serialization ----------

def test_graph_round_trip_and_result_files(tmp_path) -> None:
    from causaltwin.discovery.result_schemas import DiscoveryResult

    g = G(E("a", "b", 0), TimeSeriesEdge("b", "c", 0, EdgeType.UNORIENTED, "o-o", 0.3, 1e-4, 2e-4), E("a", "a", 1))
    assert graph_from_dict(json.loads(json.dumps(graph_to_dict(g)))) == g
    sg = StaticGraph(("x", "y"), (StaticEdge("x", "y", EdgeType.UNORIENTED, "---"),))
    assert graph_from_dict(graph_to_dict(sg)) == sg
    result = DiscoveryResult("pcmci_plus/parcorr", g, 1.5, 2, 100, {"pc_alpha": 0.01},
                             link_tests=[{"source": "a", "target": "b", "lag": 0, "p_value": 0.001}])
    paths = save_result(result, tmp_path)
    payload = json.loads(paths["graph"].read_text())
    assert payload["graph"]["counts"]["lag0"] == 2 and payload["n_episodes"] == 2
    assert paths["edges"].read_text().count("\n") == 4
    assert "p_value" in paths["tests"].read_text()
    assert result_to_dict(result)["unpruned_graph"] is None


# ---------- noise / latent data generation ----------

def test_noise_factor_one_reproduces_observed_and_scales_noise() -> None:
    from causaltwin.data.generator import generate_scenario
    from causaltwin.evaluation.sensitivity import generate_telemetry

    base = generate_scenario("NORMAL_OPERATION", 2, seed=5)
    k1 = generate_telemetry(("NORMAL_OPERATION",), 2, seed=5, noise_factor=1.0)
    k4 = generate_telemetry(("NORMAL_OPERATION",), 2, seed=5, noise_factor=4.0)
    lat = generate_telemetry(("NORMAL_OPERATION",), 2, seed=5, view="latent")
    assert k1.equals(base)
    resid1 = (k1["vibration"] - lat["vibration"]).std()
    resid4 = (k4["vibration"] - lat["vibration"]).std()
    assert resid4 / resid1 == pytest.approx(4.0, rel=0.05)
    assert (k4["coolant_command"] == base["coolant_command"]).all()  # noiseless channel unchanged
    with pytest.raises(ValueError):
        generate_telemetry(("NORMAL_OPERATION",), 1, view="latent", noise_factor=2.0)
