"""Offline validation of interventional findings against the ground truth (EVALUATION ONLY).

The estimation package reports *total* interventional influence. Here, after
estimation has finished, the Phase 1 ground-truth graph is used to say what
each finding corresponds to structurally:

* ``TRUE_DIRECT_EDGE`` -- the reference has the edge ``source -> target`` at the tested lag;
* ``INDIRECT_PATH_ONLY`` -- no such direct edge, but a directed path from ``source[t]`` to
  ``target[t + h]`` exists in the time-unrolled reference graph (mediators, feedback);
* ``NO_DIRECTED_PATH`` -- the pulse cannot reach the target at that horizon.

These labels are for offline synthetic validation. They are never fed back
into discovery or estimation and must not be shown as model predictions.
"""

from __future__ import annotations

from collections import deque
from functools import cache, lru_cache
from typing import Any

import pandas as pd

from causaltwin.evaluation.ground_truth import (
    induced_reference,
    load_ground_truth_document,
)

TRUE_DIRECT = "TRUE_DIRECT_EDGE"
INDIRECT_ONLY = "INDIRECT_PATH_ONLY"
NO_PATH = "NO_DIRECTED_PATH"
UNRESOLVED = "UNRESOLVED_OR_INSUFFICIENT_EVIDENCE"


@lru_cache(maxsize=1)
def _reference_edges() -> tuple[tuple[str, str, int], ...]:
    doc = load_ground_truth_document()
    edges = [(e["source"], e["target"], 0) for e in doc["contemporaneous_edges"]]
    edges += [(e["source"], e["target"], int(e["lag"])) for e in doc["lagged_edges"]]
    return tuple(edges)


def has_direct_edge(source: str, target: str, lag: int) -> bool:
    """Whether the reference contains ``source[t - lag] -> target[t]``."""
    return (source, target, lag) in set(_reference_edges())


@cache
def reachable_horizons(source: str, max_horizon: int) -> dict[str, frozenset[int]]:
    """For a one-step pulse on ``source`` at time 0: target -> horizons ``h`` at which ``target[h]``
    is a descendant of ``source[0]`` in the time-unrolled reference graph (the source itself at
    horizon 0 is not counted: there its value is imposed)."""
    out_edges: dict[str, list[tuple[str, int]]] = {}
    for s, t, lag in _reference_edges():
        out_edges.setdefault(s, []).append((t, lag))
    seen: set[tuple[str, int]] = set()
    queue: deque[tuple[str, int]] = deque([(source, 0)])
    while queue:
        node, time = queue.popleft()
        for child, lag in out_edges.get(node, []):
            nxt = (child, time + lag)
            if nxt[1] <= max_horizon and nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    result: dict[str, set[int]] = {}
    for node, time in seen:
        result.setdefault(node, set()).add(time)
    return {k: frozenset(v) for k, v in result.items()}


def path_exists(source: str, target: str, horizon: int) -> bool:
    return horizon in reachable_horizons(source, max(horizon, 1)).get(target, frozenset())


def reference_relation(source: str, target: str, lag: int, horizon: int) -> str:
    if has_direct_edge(source, target, lag):
        return TRUE_DIRECT
    if path_exists(source, target, horizon):
        return INDIRECT_ONLY
    return NO_PATH


def annotate_audit(audit: pd.DataFrame) -> pd.DataFrame:
    """Add evaluation-only columns to the candidate audit (never fed back to estimation)."""
    ref14 = induced_reference()
    a = audit.copy()
    rel = [reference_relation(s, t, int(lag), int(h)) for s, t, lag, h in
           zip(a["tested_source"], a["tested_target"], a["original_lag"], a["tested_horizon"], strict=True)]
    a["reference_relation"] = rel
    a["reference_direct_edge"] = [r == TRUE_DIRECT for r in rel]
    a["reference_path_exists"] = [r != NO_PATH for r in rel]
    supported = a["total_influence_supported"].astype(bool)
    a["direct_edge_confirmed_by_reference"] = supported & a["reference_direct_edge"]
    a["indirect_path_confirmed_by_reference"] = supported & ~a["reference_direct_edge"] & a["reference_path_exists"]
    a["candidate_finding"] = [UNRESOLVED if c == "INCONCLUSIVE" else r for c, r in zip(a["classification"], rel, strict=True)]
    # Was the candidate adjacency (Phase 2 output) in the induced reference at all?
    in_ref = []
    for lag, na, nb in zip(a["original_lag"], a["node_a"], a["node_b"], strict=True):
        edges = ref14.edges_at_lag(int(lag))
        in_ref.append((na, nb) in edges or (int(lag) == 0 and (nb, na) in edges))
    a["phase2_adjacency_in_reference"] = in_ref
    a["evaluation_only_columns"] = ("reference_relation;reference_direct_edge;reference_path_exists;"
                                    "direct_edge_confirmed_by_reference;indirect_path_confirmed_by_reference;"
                                    "candidate_finding;phase2_adjacency_in_reference")
    return a


def audit_summary(annotated: pd.DataFrame) -> dict[str, Any]:
    """Cross-tabulations of the interventional classification against the reference."""
    a = annotated
    ct = pd.crosstab(a["classification"], a["reference_relation"])
    fp = a[~a["phase2_adjacency_in_reference"]]
    tp = a[a["phase2_adjacency_in_reference"]]
    sup = a[a["total_influence_supported"]]
    # contemporaneous adjacencies that are real: did the interventions pick the true orientation?
    orient: dict[str, int] = {}
    for _, g in a[(a["original_lag"] == 0) & a["phase2_adjacency_in_reference"]].groupby("candidate_id"):
        true_dir = g[g["reference_direct_edge"]]
        rev = g[~g["reference_direct_edge"]]
        t_ok = bool(true_dir["total_influence_supported"].any())
        r_ok = bool(rev["total_influence_supported"].any())
        key = ("true_orientation_only" if t_ok and not r_ok else "reverse_only" if r_ok and not t_ok
               else "both_orientations_respond" if t_ok and r_ok else "neither_orientation_responds")
        orient[key] = orient.get(key, 0) + 1
    return {
        "contemporaneous_true_adjacencies_orientation_by_intervention": orient,
        "n_tests": len(a),
        "n_candidates": int(a["candidate_id"].nunique()),
        "classification_by_reference_relation": {k: {kk: int(vv) for kk, vv in v.items()}
                                                 for k, v in ct.to_dict(orient="index").items()},
        "supported_tests": len(sup),
        "supported_with_true_direct_edge": int(sup["reference_direct_edge"].sum()),
        "supported_via_indirect_path_only": int((sup["reference_relation"] == INDIRECT_ONLY).sum()),
        "supported_but_no_directed_path": int((sup["reference_relation"] == NO_PATH).sum()),
        "phase2_false_positive_tests": len(fp),
        "phase2_false_positive_tests_by_classification": {k: int(v) for k, v in fp["classification"].value_counts().items()},
        "phase2_false_positive_tests_by_reference_relation": {k: int(v) for k, v in fp["reference_relation"].value_counts().items()},
        "phase2_true_positive_tests_by_classification": {k: int(v) for k, v in tp["classification"].value_counts().items()},
    }


def tensor_reachability_check(responses: pd.DataFrame, view: str = "latent") -> pd.DataFrame:
    """Compare exact-zero responses with reachability for every tensor cell.

    By construction of the paired design, a target that the pulse cannot reach must be
    *exactly* unchanged; any nonzero response without a path would indicate broken pairing.
    A reachable target can still show an exact zero (e.g. a saturated or clipped mechanism).
    """
    r = responses[(responses["view"] == view) & (responses["response_status"] != "IMPOSED")].copy()
    max_h = int(r["horizon"].max())
    r["reference_path_exists"] = [r_h in reachable_horizons(s, max_h).get(t, frozenset())
                                  for s, t, r_h in zip(r["source"], r["target"], r["horizon"], strict=True)]
    return r


def reachability_confusion(checked: pd.DataFrame) -> dict[str, Any]:
    path, zero = checked["reference_path_exists"], checked["exact_zero"]
    det = checked["response_status"] == "DETECTED"
    return {
        "cells": len(checked),
        "path_and_nonzero": int((path & ~zero).sum()),
        "path_but_exact_zero": int((path & zero).sum()),
        "no_path_but_nonzero": int((~path & ~zero).sum()),
        "no_path_and_exact_zero": int((~path & zero).sum()),
        "detected_given_path": int((path & det).sum()),
        "detected_without_path": int((~path & det).sum()),
        "detection_rate_given_path": float((path & det).sum() / max(1, path.sum())),
    }

