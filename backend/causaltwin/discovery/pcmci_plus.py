"""PCMCI+ (Runge 2020) on independent episodes, via Tigramite.

Episodes are passed to Tigramite as a dictionary of separate series with
``analysis_mode='multiple'``: lagged samples are only formed *within* an
episode, so no artificial transition between episodes is ever created.
No link assumptions, priors or constraints are supplied.

False-discovery control
-----------------------
Tigramite's ``fdr_method`` argument to ``run_pcmciplus`` only rewrites the
returned ``p_matrix``; the graph is still thresholded at ``pc_alpha``, and
its helper counts each contemporaneous pair twice. We therefore run PCMCI+
with ``fdr_method='none'`` and, when ``fdr_method='fdr_bh'``, compute
Benjamini-Hochberg q-values ourselves over the *unique* hypotheses (each
unordered lag-0 pair once, each ordered lagged pair once) and remove links
whose q-value exceeds the threshold. Orientation marks of the surviving
links are kept exactly as PCMCI+ produced them. Because PCMCI+ p-values are
the maximum over the conditioning sets tested, BH on them is a heuristic
control, not an exact FDR guarantee; the unpruned graph is kept alongside.
"""

from __future__ import annotations

import time
import warnings
from typing import Any

import numpy as np
from scipy.stats import false_discovery_control

from causaltwin.discovery.config import PCMCIPlusConfig, PreprocessingConfig
from causaltwin.discovery.data_adapter import EpisodeData
from causaltwin.discovery.graph_parser import parse_tigramite_graph
from causaltwin.discovery.preprocessing import preprocess
from causaltwin.discovery.result_schemas import DiscoveryResult


def build_tigramite_dataframe(data: EpisodeData) -> Any:
    """Tigramite ``DataFrame`` with one dataset per independent episode."""
    from tigramite import data_processing as pp

    return pp.DataFrame(data.as_tigramite_dict(), var_names=list(data.var_names), analysis_mode="multiple")


def build_ci_test(config: PCMCIPlusConfig) -> Any:
    if config.test == "parcorr":
        from tigramite.independence_tests.parcorr import ParCorr

        return ParCorr(significance="analytic")
    if config.test == "gpdc":
        from causaltwin.discovery.nonlinear import build_gpdc_test

        return build_gpdc_test(config)
    if config.test == "cmiknn":
        from causaltwin.discovery.nonlinear import build_cmiknn_test

        return build_cmiknn_test(config)
    raise ValueError(f"unknown CI test {config.test!r}")


def bh_qvalues(p_matrix: np.ndarray, tau_min: int, tau_max: int) -> np.ndarray:
    """Benjamini-Hochberg q-values over unique link hypotheses (NaN where untested)."""
    n = p_matrix.shape[0]
    q = np.full_like(p_matrix, np.nan, dtype=float)
    keys: list[tuple[int, int, int]] = []
    pvals: list[float] = []
    for tau in range(tau_min, tau_max + 1):
        for i in range(n):
            for j in range(n):
                if tau == 0 and i >= j:
                    continue
                p = p_matrix[i, j, tau] if tau else max(p_matrix[i, j, 0], p_matrix[j, i, 0])
                if np.isfinite(p):
                    keys.append((i, j, tau))
                    pvals.append(float(p))
    if not pvals:
        return q
    adjusted = false_discovery_control(np.clip(np.asarray(pvals), 0.0, 1.0), method="bh")
    for (i, j, tau), value in zip(keys, adjusted, strict=True):
        q[i, j, tau] = value
        if tau == 0:
            q[j, i, 0] = value
    return q


def prune_graph(graph: np.ndarray, q_matrix: np.ndarray, alpha: float) -> np.ndarray:
    """Remove links with q > alpha; marks of the remaining links are untouched."""
    pruned = graph.copy()
    drop = ~(q_matrix <= alpha)  # NaN q (untested) also drops a present link conservatively
    pruned[drop & (graph != "")] = ""
    return pruned


def _link_tests(data: EpisodeData, graph: np.ndarray, unpruned: np.ndarray, val: np.ndarray,
                p: np.ndarray, q: np.ndarray | None, tau_min: int) -> list[dict[str, Any]]:
    rows = []
    n = data.n_variables
    for tau in range(tau_min, graph.shape[2]):
        for i in range(n):
            for j in range(n):
                if tau == 0 and i == j:
                    continue
                rows.append({
                    "source": data.var_names[i],
                    "target": data.var_names[j],
                    "lag": tau,
                    "statistic": float(val[i, j, tau]),
                    "p_value": float(p[i, j, tau]),
                    "q_value": None if q is None or not np.isfinite(q[i, j, tau]) else float(q[i, j, tau]),
                    "mark_unpruned": str(unpruned[i, j, tau]),
                    "mark_final": str(graph[i, j, tau]),
                })
    return rows


def run_pcmciplus(
    data: EpisodeData,
    config: PCMCIPlusConfig = PCMCIPlusConfig(),
    preprocessing: PreprocessingConfig = PreprocessingConfig(),
) -> DiscoveryResult:
    """Run PCMCI+ on observed episodes and return a parsed, provenance-rich result."""
    from tigramite.pcmci import PCMCI

    prepared, scaling = preprocess(data, preprocessing)
    if config.test == "gpdc" and prepared.total_samples > config.gpdc_max_samples:
        raise ValueError(
            f"GPDC on {prepared.total_samples} time points exceeds gpdc_max_samples="
            f"{config.gpdc_max_samples}; reduce episodes/window or raise the limit explicitly"
        )
    if config.test == "cmiknn" and prepared.total_samples > config.cmiknn_max_samples:
        raise ValueError(
            f"CMIknn on {prepared.total_samples} time points exceeds cmiknn_max_samples="
            f"{config.cmiknn_max_samples}; this test is a small pilot diagnostic"
        )
    dataframe = build_tigramite_dataframe(prepared)
    ci_test = build_ci_test(config)
    pcmci = PCMCI(dataframe=dataframe, cond_ind_test=ci_test, verbosity=0)

    start = time.perf_counter()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # sklearn GP convergence chatter for GPDC
        out = pcmci.run_pcmciplus(
            tau_min=config.tau_min,
            tau_max=config.tau_max,
            pc_alpha=config.pc_alpha,
            contemp_collider_rule=config.contemp_collider_rule,
            conflict_resolution=config.conflict_resolution,
            max_conds_dim=config.max_conds_dim,
            fdr_method="none",
        )
    runtime = time.perf_counter() - start

    raw_graph = np.asarray(out["graph"])
    val = np.asarray(out["val_matrix"], dtype=float)
    p = np.asarray(out["p_matrix"], dtype=float)
    unpruned = parse_tigramite_graph(raw_graph, prepared.var_names, val, p, None, config.tau_min)
    q = None
    final_graph = raw_graph
    if config.fdr_method == "fdr_bh":
        q = bh_qvalues(p, config.tau_min, config.tau_max)
        final_graph = prune_graph(raw_graph, q, config.effective_fdr_alpha)
    parsed = parse_tigramite_graph(final_graph, prepared.var_names, val, p, q, config.tau_min)

    raw: dict[str, np.ndarray] = {"graph": raw_graph, "val_matrix": val, "p_matrix": p, "final_graph": final_graph}
    if q is not None:
        raw["q_matrix"] = q
    return DiscoveryResult(
        method=f"pcmci_plus/{config.test}",
        graph=parsed,
        unpruned_graph=unpruned,
        runtime_seconds=runtime,
        n_episodes=prepared.n_episodes,
        total_samples=prepared.total_samples,
        config={"pcmci": config.to_dict(), "preprocessing": preprocessing.to_dict()},
        raw=raw,
        link_tests=_link_tests(prepared, final_graph, raw_graph, val, p, q, config.tau_min),
        metadata={
            "ci_test": ci_test.measure,
            "scaling": None if scaling is None else scaling.to_dict(),
            "steps_per_episode": sorted(set(prepared.steps_per_episode)),
            "scenario_counts": prepared.scenario_counts(),
            "ambiguous_triples": len(out.get("ambiguous_triples", []) or []),
            "data_provenance": prepared.provenance,
            "tigramite_analysis_mode": "multiple",
        },
    )


def select_pc_alpha(
    dev_data: EpisodeData,
    candidates: tuple[float, ...] = (0.001, 0.005, 0.01, 0.05),
    config: PCMCIPlusConfig = PCMCIPlusConfig(),
    preprocessing: PreprocessingConfig = PreprocessingConfig(),
) -> dict[str, Any]:
    """Choose ``pc_alpha`` without any ground truth, on *development* episodes.

    Uses Tigramite's built-in selection (``run_pcmciplus`` with a list of
    ``pc_alpha`` values): for each candidate, one DAG member of the returned
    equivalence class is fitted and scored with the CI test's model-selection
    criterion (AIC for ParCorr); the best-scoring alpha wins. The development
    episodes must come from a different seed than the evaluation episodes.
    """
    from tigramite.pcmci import PCMCI

    prepared, _ = preprocess(dev_data, preprocessing)
    pcmci = PCMCI(dataframe=build_tigramite_dataframe(prepared), cond_ind_test=build_ci_test(config), verbosity=0)
    start = time.perf_counter()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        out = pcmci.run_pcmciplus(
            tau_min=config.tau_min, tau_max=config.tau_max, pc_alpha=list(candidates),
            contemp_collider_rule=config.contemp_collider_rule,
            conflict_resolution=config.conflict_resolution, fdr_method="none",
        )
    return {
        "selected_pc_alpha": float(out["optimal_alpha"]),
        "candidates": list(candidates),
        "criterion": "Tigramite PCMCI+ model selection (ParCorr: AIC of one DAG in the returned class)",
        "dev_episodes": prepared.n_episodes,
        "dev_samples": prepared.total_samples,
        "dev_provenance": prepared.provenance,
        "runtime_seconds": time.perf_counter() - start,
    }
