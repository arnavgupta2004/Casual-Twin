"""Discovery algorithms on small synthetic processes with graphs defined in this file.

None of these tests touches the compressor ground truth.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("tigramite")
pytest.importorskip("causallearn")

from causaltwin.discovery.config import PCMCIPlusConfig, PreprocessingConfig, StaticBaselineConfig
from causaltwin.discovery.data_adapter import EpisodeData
from causaltwin.discovery.graph_parser import GraphParseError, parse_causallearn_graph, parse_tigramite_graph
from causaltwin.discovery.nonlinear import gpdc_available
from causaltwin.discovery.pcmci_plus import bh_qvalues, prune_graph, run_pcmciplus
from causaltwin.discovery.result_schemas import EdgeType
from causaltwin.discovery.static_baselines import build_two_slice_samples, run_static_baseline, two_slice_names

NAMES = ("a", "b", "c", "d")
NOPRE = PreprocessingConfig(expected_steps=None)


def toy_episodes(n_episodes: int = 6, n_steps: int = 300, seed: int = 0, nonlinear: bool = False) -> EpisodeData:
    """a_t = 0.7 a_{t-1} + e;  b_t = 0.6 a_t + 0.3 b_{t-1} + e;  c_t = 0.6 b_{t-1} + e;  d independent noise.

    b keeps unit-variance noise: a near-deterministic child of a would screen off a's own
    history in finite samples (a real PCMCI+ near-faithfulness effect, see methodology doc).
    """
    rng = np.random.default_rng(seed)
    arrays = []
    for _ in range(n_episodes):
        x = np.zeros((n_steps, 4))
        e = rng.normal(size=(n_steps, 4))
        for t in range(1, n_steps):
            x[t, 0] = 0.7 * x[t - 1, 0] + e[t, 0]
            f = np.sin(1.5 * x[t, 0]) * 1.5 if nonlinear else 0.6 * x[t, 0]
            x[t, 1] = f + 0.3 * x[t - 1, 1] + e[t, 1]
            x[t, 2] = 0.6 * x[t - 1, 1] + 0.5 * e[t, 2]
            x[t, 3] = e[t, 3]
        arrays.append(x)
    n = len(arrays)
    return EpisodeData(tuple(arrays), tuple(f"e{i}" for i in range(n)), ("T",) * n, NAMES, (0,) * n)


def test_pcmciplus_recovers_a_known_linear_graph() -> None:
    result = run_pcmciplus(toy_episodes(), PCMCIPlusConfig(pc_alpha=0.01), NOPRE)
    g = result.graph
    lag0 = {e.adjacency_key() for e in g.edges_at_lag(0)}
    lag1 = {(e.source, e.target) for e in g.edges_at_lag(1)}
    assert ("a", "b", 0) in lag0
    assert {("a", "a"), ("b", "b"), ("b", "c")} <= lag1
    assert not any("d" in (e.source, e.target) for e in g.edges if not (e.source == e.target == "d"))
    assert result.raw["graph"].shape == (4, 4, 2)
    assert result.metadata["tigramite_analysis_mode"] == "multiple"
    assert result.n_episodes == 6 and result.total_samples == 1800


def test_pcmciplus_is_reproducible() -> None:
    data = toy_episodes(n_episodes=3, n_steps=200)
    r1 = run_pcmciplus(data, PCMCIPlusConfig(), NOPRE)
    r2 = run_pcmciplus(data, PCMCIPlusConfig(), NOPRE)
    assert r1.graph == r2.graph
    np.testing.assert_array_equal(r1.raw["p_matrix"], r2.raw["p_matrix"])


def test_fdr_pruning_only_removes_links() -> None:
    result = run_pcmciplus(toy_episodes(n_episodes=3, n_steps=200), PCMCIPlusConfig(fdr_method="fdr_bh"), NOPRE)
    assert result.unpruned_graph is not None
    final = {e.adjacency_key(): e.mark for e in result.graph.edges}
    raw = {e.adjacency_key(): e.mark for e in result.unpruned_graph.edges}
    assert set(final) <= set(raw)
    assert all(raw[k] == m for k, m in final.items())  # marks are untouched


def test_bh_counts_each_contemporaneous_pair_once() -> None:
    p = np.full((2, 2, 2), 0.5)
    p[0, 1, 0] = p[1, 0, 0] = 0.01
    q = bh_qvalues(p, 0, 1)
    # 1 contemporaneous pair + 4 lagged links = 5 hypotheses
    assert np.isclose(q[0, 1, 0], 0.01 * 5)
    assert q[0, 1, 0] == q[1, 0, 0]
    assert np.isnan(q[0, 0, 0])
    g = np.full((2, 2, 2), "", dtype="<U3")
    g[0, 1, 0], g[1, 0, 0] = "-->", "<--"
    assert (prune_graph(g, q, 0.01) == "").all()
    assert prune_graph(g, q, 0.06)[0, 1, 0] == "-->"


@pytest.mark.skipif(not gpdc_available()[0], reason="GPDC dependencies not installed")
def test_gpdc_pcmciplus_runs_on_a_small_nonlinear_example() -> None:
    data = toy_episodes(n_episodes=2, n_steps=120, nonlinear=True)
    result = run_pcmciplus(data, PCMCIPlusConfig(test="gpdc", pc_alpha=0.05, gpdc_max_samples=300), NOPRE)
    assert result.method == "pcmci_plus/gpdc"
    assert result.metadata["ci_test"] == "gp_dc"
    lag1 = {(e.source, e.target) for e in result.graph.edges_at_lag(1)}
    assert ("a", "a") in lag1


def test_gpdc_refuses_oversized_runs() -> None:
    with pytest.raises(ValueError, match="gpdc_max_samples"):
        run_pcmciplus(toy_episodes(n_episodes=2, n_steps=200), PCMCIPlusConfig(test="gpdc", gpdc_max_samples=100), NOPRE)


def _graph(n: int, tau_max: int = 1) -> np.ndarray:
    return np.full((n, n, tau_max + 1), "", dtype="<U3")


def test_parse_tigramite_marks() -> None:
    g = _graph(4)
    g[0, 1, 0], g[1, 0, 0] = "-->", "<--"
    g[1, 2, 0] = g[2, 1, 0] = "o-o"
    g[2, 3, 0] = g[3, 2, 0] = "x-x"
    g[0, 0, 1] = "-->"
    g[3, 1, 1] = "-->"
    val = np.arange(32, dtype=float).reshape(4, 4, 2)
    parsed = parse_tigramite_graph(g, NAMES, val_matrix=val)
    by = {(e.source, e.target, e.lag): e for e in parsed.edges}
    assert by[("a", "b", 0)].edge_type is EdgeType.DIRECTED
    assert ("b", "a", 0) not in by  # mirror entry not duplicated
    assert by[("b", "c", 0)].edge_type is EdgeType.UNORIENTED
    assert by[("c", "d", 0)].edge_type is EdgeType.CONFLICTING
    assert by[("d", "b", 1)].edge_type is EdgeType.DIRECTED and by[("d", "b", 1)].lag == 1
    assert by[("a", "a", 1)].statistic == val[0, 0, 1]
    assert len(parsed.edges) == 5
    assert parsed.counts()["lag0_conflicting"] == 1


def test_parse_tigramite_rejects_asymmetric_marks() -> None:
    g = _graph(2)
    g[0, 1, 0] = "-->"
    with pytest.raises(GraphParseError):
        parse_tigramite_graph(g, ("a", "b"))


def test_parse_causallearn_endpoints() -> None:
    adj = np.zeros((4, 4), dtype=int)
    adj[0, 1], adj[1, 0] = -1, 1  # a -> b
    adj[2, 1], adj[1, 2] = -1, 1  # c -> b
    adj[2, 3] = adj[3, 2] = -1  # c --- d
    adj[0, 3] = adj[3, 0] = 1  # a <-> d
    g = parse_causallearn_graph(adj, NAMES)
    kinds = {(e.node_a, e.node_b): e.edge_type for e in g.edges}
    assert kinds == {("a", "b"): EdgeType.DIRECTED, ("c", "b"): EdgeType.DIRECTED,
                     ("c", "d"): EdgeType.UNORIENTED, ("a", "d"): EdgeType.BIDIRECTED}


def test_two_slice_samples_take_one_transition_per_episode() -> None:
    data = toy_episodes(n_episodes=7, n_steps=50)
    x, names = build_two_slice_samples(data, transition_step=20)
    assert x.shape == (7, 8)
    assert names == two_slice_names(NAMES) and names[0] == "a[t-1]" and names[4] == "a[t]"
    for k, arr in enumerate(data.arrays):
        np.testing.assert_array_equal(x[k, :4], arr[19])
        np.testing.assert_array_equal(x[k, 4:], arr[20])


def test_two_slice_respects_window_offsets_and_bounds() -> None:
    data = toy_episodes(n_episodes=5, n_steps=50).window(10, 40)
    x, _ = build_two_slice_samples(data, transition_step=20)
    np.testing.assert_array_equal(x[0, 4:], data.arrays[0][10])
    from causaltwin.discovery.data_adapter import TelemetryValidationError

    with pytest.raises(TelemetryValidationError):
        build_two_slice_samples(data, transition_step=10)  # t-1 = 9 is outside the window


@pytest.mark.parametrize("method", ["pc", "ges"])
def test_static_baselines_run_and_respect_time_order(method: str) -> None:
    data = toy_episodes(n_episodes=400, n_steps=40, seed=2)
    result = run_static_baseline(data, StaticBaselineConfig(method=method, transition_step=30, alpha=0.01))
    assert result.total_samples == 400
    adj = {e.adjacency_key() for e in result.graph.edges}
    assert ("b[t-1]", "c[t]") in adj  # the lagged b -> c link
    if method == "pc":
        for e in result.graph.edges:
            if e.edge_type is EdgeType.DIRECTED:
                assert not (e.node_a.endswith("[t]") and e.node_b.endswith("[t-1]"))


def test_static_baseline_refuses_tiny_samples() -> None:
    from causaltwin.discovery.data_adapter import TelemetryValidationError

    with pytest.raises(TelemetryValidationError):
        run_static_baseline(toy_episodes(n_episodes=3, n_steps=40), StaticBaselineConfig(transition_step=10))


def test_discover_dispatch_rejects_unknown_method() -> None:
    from causaltwin.discovery import discover

    with pytest.raises(ValueError):
        discover(toy_episodes(n_episodes=2, n_steps=30), "lingam")


def test_edge_frame_columns() -> None:
    from causaltwin.discovery.serialization import edges_frame

    result = run_pcmciplus(toy_episodes(n_episodes=2, n_steps=150), PCMCIPlusConfig(), NOPRE)
    frame = edges_frame(result.graph)
    assert isinstance(frame, pd.DataFrame)
    assert {"source", "target", "lag", "edge_type", "mark", "p_value", "q_value"} <= set(frame.columns)
