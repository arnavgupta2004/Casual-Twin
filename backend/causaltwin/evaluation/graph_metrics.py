"""Graph-recovery metrics, reported separately for contemporaneous and lagged links.

Definitions
-----------
Contemporaneous (lag 0)
    Skeleton: unordered pairs. TP/FP/FN, precision, recall, F1;
    ``skeleton_errors = FP + FN``. Orientation is scored only on TP
    adjacencies (see :mod:`orientation_metrics`).
Lagged (each lag separately)
    Directed by time order, so adjacency and direction coincide. A predicted
    ``X[t-k] -> Y[t]`` is a TP iff that exact link is in the truth. Links at
    lags beyond the true maximum lag are all false positives.
    ``directed_errors = FP + FN``. Recall is also split into autoregressive
    (``X -> X``) and cross-variable links.
SHD (CPDAG convention, documented choice)
    ``SHD = FP_adj + FN_adj + (#TP contemporaneous adjacencies not oriented
    exactly as in the truth) + lagged FP + lagged FN``. A reversed, unoriented
    or conflicting TP edge each add 1. This means SHD penalises unresolved
    edges even though orientation *accuracy* does not; both are reported.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from causaltwin.discovery.result_schemas import StaticGraph, TimeSeriesGraph
from causaltwin.evaluation.ground_truth import ReferenceGraph, two_slice_block, two_slice_reference
from causaltwin.evaluation.orientation_metrics import orientation_status, summarise_orientations


def prf(tp: int, fp: int, fn: int) -> dict[str, float | None]:
    precision = None if tp + fp == 0 else tp / (tp + fp)
    recall = None if tp + fn == 0 else tp / (tp + fn)
    if precision is None or recall is None or precision + recall == 0:
        f1 = 0.0 if (tp + fp > 0 and tp + fn > 0) else None
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return {"precision": precision, "recall": recall, "f1": f1}


def contemporaneous_metrics(graph: TimeSeriesGraph, ref: ReferenceGraph) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    true_dir = {tuple(sorted(e)): e for e in ref.contemporaneous}
    predicted = {e.adjacency_key()[:2]: e for e in graph.edges_at_lag(0)}
    tp_keys = set(predicted) & set(true_dir)
    fp_keys = set(predicted) - set(true_dir)
    fn_keys = set(true_dir) - set(predicted)

    rows, statuses = [], []
    for key in sorted(tp_keys):
        e = predicted[key]
        status = orientation_status(true_dir[key], e.edge_type, (e.source, e.target))
        statuses.append(status)
        rows.append({"lag": 0, "source": e.source, "target": e.target, "mark": e.mark,
                     "edge_type": e.edge_type.value, "true_source": true_dir[key][0],
                     "true_target": true_dir[key][1], "status": "TP", "orientation": status})
    for key in sorted(fp_keys):
        e = predicted[key]
        rows.append({"lag": 0, "source": e.source, "target": e.target, "mark": e.mark,
                     "edge_type": e.edge_type.value, "true_source": None, "true_target": None,
                     "status": "FP", "orientation": None})
    for key in sorted(fn_keys):
        s, t = true_dir[key]
        rows.append({"lag": 0, "source": None, "target": None, "mark": None, "edge_type": None,
                     "true_source": s, "true_target": t, "status": "FN", "orientation": None})

    orient = summarise_orientations(statuses)
    all_pred = list(predicted.values())
    metrics = {
        "n_true": len(true_dir),
        "n_predicted": len(predicted),
        "tp": len(tp_keys),
        "fp": len(fp_keys),
        "fn": len(fn_keys),
        **prf(len(tp_keys), len(fp_keys), len(fn_keys)),
        "skeleton_errors": len(fp_keys) + len(fn_keys),
        **orient.to_dict(),
        "predicted_directed": sum(e.is_directed for e in all_pred),
        "predicted_unoriented_total": sum(e.edge_type.value == "unoriented" for e in all_pred),
        "predicted_conflicting_total": sum(e.edge_type.value == "conflicting" for e in all_pred),
        "fp_directed": sum(predicted[k].is_directed for k in fp_keys),
    }
    return metrics, rows


def lagged_metrics(graph: TimeSeriesGraph, ref: ReferenceGraph, lag: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    truth = set(ref.edges_at_lag(lag))
    pred = {(e.source, e.target) for e in graph.edges_at_lag(lag)}
    tp, fp, fn = pred & truth, pred - truth, truth - pred
    ar_truth = {e for e in truth if e[0] == e[1]}
    cross_truth = truth - ar_truth
    rows = (
        [{"lag": lag, "source": s, "target": t, "mark": "-->", "edge_type": "directed", "true_source": s,
          "true_target": t, "status": "TP", "orientation": "correct"} for s, t in sorted(tp)]
        + [{"lag": lag, "source": s, "target": t, "mark": "-->", "edge_type": "directed", "true_source": None,
            "true_target": None, "status": "FP", "orientation": None} for s, t in sorted(fp)]
        + [{"lag": lag, "source": None, "target": None, "mark": None, "edge_type": None, "true_source": s,
            "true_target": t, "status": "FN", "orientation": None} for s, t in sorted(fn)]
    )
    metrics = {
        "lag": lag,
        "n_true": len(truth),
        "n_predicted": len(pred),
        "tp": len(tp),
        "fp": len(fp),
        "fn": len(fn),
        **prf(len(tp), len(fp), len(fn)),
        "directed_errors": len(fp) + len(fn),
        "autoregressive_true": len(ar_truth),
        "autoregressive_found": len(tp & ar_truth),
        "cross_true": len(cross_truth),
        "cross_found": len(tp & cross_truth),
        "fp_autoregressive": sum(1 for s, t in fp if s == t),
        "fp_cross": sum(1 for s, t in fp if s != t),
    }
    return metrics, rows


def evaluate_time_series(graph: TimeSeriesGraph, ref: ReferenceGraph) -> dict[str, Any]:
    """Full evaluation of a PCMCI+ graph. Returns metrics and an edge-level table."""
    if set(graph.var_names) != set(ref.var_names):
        raise ValueError("graph and reference use different variables")
    contemp, rows = (None, [])
    if graph.tau_min == 0:
        contemp, rows = contemporaneous_metrics(graph, ref)
    by_lag = []
    for lag in range(max(1, graph.tau_min), graph.tau_max + 1):
        m, r = lagged_metrics(graph, ref, lag)
        by_lag.append(m)
        rows.extend(r)
    # true lagged links at lags that were not searched are missed
    unsearched_fn = sum(len(v) for k, v in ref.lagged.items() if k > graph.tau_max)
    lagged_fp = sum(m["fp"] for m in by_lag)
    lagged_fn = sum(m["fn"] for m in by_lag) + unsearched_fn
    lagged_tp = sum(m["tp"] for m in by_lag)
    shd = lagged_fp + lagged_fn
    if contemp is not None:
        shd += contemp["fp"] + contemp["fn"] + (contemp["tp"] - contemp["oriented_correct"])
    return {
        "contemporaneous": contemp,
        "lagged_by_lag": by_lag,
        "lagged_all": {"tp": lagged_tp, "fp": lagged_fp, "fn": lagged_fn, **prf(lagged_tp, lagged_fp, lagged_fn),
                       "unsearched_true_links": unsearched_fn},
        "shd": shd,
        "edge_table": pd.DataFrame(rows),
    }


def evaluate_two_slice(graph: StaticGraph, ref: ReferenceGraph) -> dict[str, Any]:
    """Score a PC/GES two-slice graph against the 49-edge unrolled truth, per block."""
    truth = two_slice_reference(ref)
    true_by_key = {tuple(sorted(e)): e for e in truth}
    pred_by_key = {e.adjacency_key(): e for e in graph.edges}
    out: dict[str, Any] = {}
    rows = []
    for block in ("previous_slice", "current_slice", "cross_slice", "all"):
        def in_block(k: tuple[str, str], b: str = block) -> bool:
            return b == "all" or two_slice_block(*k) == b
        t_keys = {k for k in true_by_key if in_block(k)}
        p_keys = {k for k in pred_by_key if in_block(k)}
        tp, fp, fn = t_keys & p_keys, p_keys - t_keys, t_keys - p_keys
        statuses = []
        for k in tp:
            e = pred_by_key[k]
            statuses.append(orientation_status(true_by_key[k], e.edge_type, (e.node_a, e.node_b)))
        orient = summarise_orientations(statuses)
        out[block] = {"n_true": len(t_keys), "n_predicted": len(p_keys), "tp": len(tp), "fp": len(fp),
                      "fn": len(fn), **prf(len(tp), len(fp), len(fn)), **orient.to_dict()}
        if block == "all":
            out["shd"] = len(fp) + len(fn) + (len(tp) - orient.correct)
            for k in sorted(tp | fp):
                e = pred_by_key[k]
                rows.append({"node_a": e.node_a, "node_b": e.node_b, "mark": e.mark, "block": two_slice_block(*k),
                             "status": "TP" if k in tp else "FP",
                             "orientation": orientation_status(true_by_key[k], e.edge_type, (e.node_a, e.node_b))
                             if k in tp else None})
            for k in sorted(fn):
                s, t = true_by_key[k]
                rows.append({"node_a": s, "node_b": t, "mark": None, "block": two_slice_block(*k),
                             "status": "FN", "orientation": None})
    out["edge_table"] = pd.DataFrame(rows)
    return out


def flatten_time_series_metrics(ev: dict[str, Any]) -> dict[str, Any]:
    """One flat row (for CSV tables) from :func:`evaluate_time_series` output."""
    row: dict[str, Any] = {"shd": ev["shd"]}
    if ev["contemporaneous"] is not None:
        for k, v in ev["contemporaneous"].items():
            row[f"c_{k}"] = v
    for m in ev["lagged_by_lag"]:
        for k, v in m.items():
            if k != "lag":
                row[f"l{m['lag']}_{k}"] = v
    return row
