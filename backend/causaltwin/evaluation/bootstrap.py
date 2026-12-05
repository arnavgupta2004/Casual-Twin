"""Edge stability under episode-level resampling.

The resampling unit is the *episode*, never the time row: rows inside an
episode are autocorrelated, so row-level bootstrap would fake independence.
Two schemes are offered:

* ``subsample`` (default): draw a fraction of episodes without replacement,
  stratified by scenario. No episode appears twice, so the CI tests never see
  duplicated series.
* ``bootstrap``: draw episodes with replacement (stratified). Duplicated
  episodes make p-values over-confident; offered for comparison only.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from typing import Literal

import numpy as np
import pandas as pd

from causaltwin.discovery.result_schemas import EdgeType, TimeSeriesGraph

Scheme = Literal["subsample", "bootstrap"]
STABLE_THRESHOLD = 0.8
UNSTABLE_LOW = 0.2


def episode_resamples(
    scenarios: Sequence[str],
    n_resamples: int,
    fraction: float = 0.5,
    scheme: Scheme = "subsample",
    seed: int = 0,
) -> list[np.ndarray]:
    """Index arrays of episodes for each resample, stratified by scenario label."""
    if not 0 < fraction <= 1:
        raise ValueError("fraction must lie in (0, 1]")
    if scheme not in ("subsample", "bootstrap"):
        raise ValueError("scheme must be 'subsample' or 'bootstrap'")
    rng = np.random.default_rng(seed)
    groups: dict[str, list[int]] = defaultdict(list)
    for i, s in enumerate(scenarios):
        groups[s].append(i)
    out = []
    for _ in range(n_resamples):
        picks = []
        for label in sorted(groups):
            members = np.asarray(groups[label])
            if scheme == "subsample":
                k = max(1, int(round(fraction * len(members))))
                picks.append(rng.choice(members, size=k, replace=False))
            else:
                picks.append(rng.choice(members, size=len(members), replace=True))
        out.append(np.sort(np.concatenate(picks)))
    return out


def edge_stability(graphs: Sequence[TimeSeriesGraph]) -> pd.DataFrame:
    """Frequency of every adjacency and of each orientation across resampled graphs.

    Columns: ``source, target, lag`` (lag-0 pairs in variable order),
    ``adjacency_frequency``, ``forward_frequency`` (``source -> target``),
    ``backward_frequency``, ``unoriented_frequency``, ``conflicting_frequency``,
    ``stability_class`` (``stable`` >= 0.8, ``unstable`` in [0.2, 0.8), ``rare`` < 0.2).
    """
    if not graphs:
        raise ValueError("no graphs")
    n = len(graphs)
    order = {v: i for i, v in enumerate(graphs[0].var_names)}
    counts: dict[tuple[str, str, int], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for g in graphs:
        for e in g.edges:
            if e.lag == 0:
                a, b = sorted((e.source, e.target), key=order.__getitem__)
                key = (a, b, 0)
                c = counts[key]
                c["adjacency"] += 1
                if e.edge_type is EdgeType.DIRECTED:
                    c["forward" if (e.source, e.target) == (a, b) else "backward"] += 1
                elif e.edge_type is EdgeType.UNORIENTED:
                    c["unoriented"] += 1
                elif e.edge_type is EdgeType.CONFLICTING:
                    c["conflicting"] += 1
                else:
                    c["other"] += 1
            else:
                c = counts[(e.source, e.target, e.lag)]
                c["adjacency"] += 1
                c["forward"] += 1
    rows = []
    for (s, t, lag), c in counts.items():
        freq = c["adjacency"] / n
        rows.append({
            "source": s, "target": t, "lag": lag,
            "adjacency_frequency": freq,
            "forward_frequency": c["forward"] / n,
            "backward_frequency": c["backward"] / n,
            "unoriented_frequency": c["unoriented"] / n,
            "conflicting_frequency": c["conflicting"] / n,
            "stability_class": "stable" if freq >= STABLE_THRESHOLD else ("unstable" if freq >= UNSTABLE_LOW else "rare"),
        })
    frame = pd.DataFrame(rows)
    return frame.sort_values(["lag", "adjacency_frequency", "source", "target"],
                             ascending=[True, False, True, True]).reset_index(drop=True)


def annotate_stability_with_truth(table: pd.DataFrame, contemporaneous: set[tuple[str, str]],
                                  lagged: dict[int, set[tuple[str, str]]]) -> pd.DataFrame:
    """Add ``in_ground_truth`` and ``true_direction`` (evaluation only, after resampling)."""
    out = table.copy()
    in_truth, direction = [], []
    for row in out.itertuples(index=False):
        if row.lag == 0:
            if (row.source, row.target) in contemporaneous:
                in_truth.append(True)
                direction.append("forward")
            elif (row.target, row.source) in contemporaneous:
                in_truth.append(True)
                direction.append("backward")
            else:
                in_truth.append(False)
                direction.append(None)
        else:
            hit = (row.source, row.target) in lagged.get(int(row.lag), set())
            in_truth.append(hit)
            direction.append("forward" if hit else None)
    out["in_ground_truth"] = in_truth
    out["true_direction"] = direction
    return out


def stability_matrix(table: pd.DataFrame, var_names: Sequence[str], lag: int) -> pd.DataFrame:
    """Square adjacency-frequency matrix (rows = source, cols = target) for heatmaps/CSV."""
    m = pd.DataFrame(0.0, index=list(var_names), columns=list(var_names))
    for row in table[table["lag"] == lag].itertuples(index=False):
        m.loc[row.source, row.target] = row.adjacency_frequency
        if lag == 0:
            m.loc[row.target, row.source] = row.adjacency_frequency
    return m
