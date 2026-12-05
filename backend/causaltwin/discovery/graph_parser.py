"""Parse raw algorithm output into :mod:`result_schemas` graphs without changing marks.

Tigramite (PCMCI+) semantics, from ``PCMCI.run_pcmciplus``:

* ``graph[i, j, tau] == '-->'`` for ``tau > 0``: ``X^i_{t-tau} -> X^j_t``.
* ``graph[i, j, 0] == '-->'`` with ``graph[j, i, 0] == '<--'``: ``X^i_t -> X^j_t``.
* ``graph[i, j, 0] == 'o-o'`` (symmetric): adjacency, orientation unidentified.
* ``graph[i, j, 0] == 'x-x'`` (symmetric): conflicting orientation rules.
* ``''``: no link.

causal-learn semantics (``GeneralGraph.graph``):
``G[i, j] == -1 and G[j, i] == 1``: ``i -> j``; both ``-1``: undirected;
both ``1``: bidirected; both ``0``: no edge.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from causaltwin.discovery.result_schemas import (
    EdgeType,
    StaticEdge,
    StaticGraph,
    TimeSeriesEdge,
    TimeSeriesGraph,
)

_REVERSE = {"-->": "<--", "<--": "-->", "o-o": "o-o", "x-x": "x-x", "o->": "<-o", "<-o": "o->",
            "<->": "<->", "x->": "<-x", "<-x": "x->", "": ""}


class GraphParseError(ValueError):
    """Raised when an algorithm returned an internally inconsistent graph."""


def classify_mark(mark: str) -> EdgeType:
    if mark in ("-->", "<--"):
        return EdgeType.DIRECTED
    if mark in ("o-o", "---"):
        return EdgeType.UNORIENTED
    if mark == "x-x":
        return EdgeType.CONFLICTING
    if mark == "<->":
        return EdgeType.BIDIRECTED
    return EdgeType.PARTIAL


def _opt(matrix: np.ndarray | None, i: int, j: int, tau: int) -> float | None:
    if matrix is None:
        return None
    value = float(matrix[i, j, tau])
    return value if np.isfinite(value) else None


def parse_tigramite_graph(
    graph: np.ndarray,
    var_names: Sequence[str],
    val_matrix: np.ndarray | None = None,
    p_matrix: np.ndarray | None = None,
    q_matrix: np.ndarray | None = None,
    tau_min: int = 0,
) -> TimeSeriesGraph:
    """Convert a Tigramite ``graph`` array of shape ``(N, N, tau_max + 1)``."""
    graph = np.asarray(graph)
    n = len(var_names)
    if graph.ndim != 3 or graph.shape[:2] != (n, n):
        raise GraphParseError(f"graph shape {graph.shape} does not match {n} variables")
    tau_max = graph.shape[2] - 1
    edges: list[TimeSeriesEdge] = []

    for i in range(n):
        for j in range(n):
            mark = str(graph[i, j, 0])
            if mark != str(_REVERSE.get(str(graph[j, i, 0]), "?")) and not (mark == "" and graph[j, i, 0] == ""):
                raise GraphParseError(
                    f"asymmetric contemporaneous marks {var_names[i]}/{var_names[j]}: "
                    f"{mark!r} vs {graph[j, i, 0]!r}"
                )
    for i in range(n):
        if graph[i, i, 0] != "":
            raise GraphParseError(f"self-loop at lag 0 for {var_names[i]}")

    for i in range(n):
        for j in range(n):
            for tau in range(tau_max + 1):
                mark = str(graph[i, j, tau])
                if mark == "":
                    continue
                stats = dict(statistic=_opt(val_matrix, i, j, tau), p_value=_opt(p_matrix, i, j, tau),
                             q_value=_opt(q_matrix, i, j, tau))
                if tau > 0:
                    if mark != "-->":
                        raise GraphParseError(f"lagged link with mark {mark!r}; expected '-->'")
                    edges.append(TimeSeriesEdge(var_names[i], var_names[j], tau, EdgeType.DIRECTED, mark, **stats))
                    continue
                kind = classify_mark(mark)
                if kind is EdgeType.DIRECTED:
                    if mark == "-->":
                        edges.append(TimeSeriesEdge(var_names[i], var_names[j], 0, kind, mark, **stats))
                    # '<--' is the mirror entry of an edge already recorded from the other side
                elif i < j:
                    edges.append(TimeSeriesEdge(var_names[i], var_names[j], 0, kind, mark, **stats))
    return TimeSeriesGraph(tuple(var_names), tau_min, tau_max, tuple(edges))


def parse_causallearn_graph(adjacency: np.ndarray, node_names: Sequence[str]) -> StaticGraph:
    """Convert causal-learn's endpoint matrix into a :class:`StaticGraph`."""
    g = np.asarray(adjacency)
    n = len(node_names)
    if g.shape != (n, n):
        raise GraphParseError(f"adjacency shape {g.shape} does not match {n} nodes")
    edges: list[StaticEdge] = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = int(g[i, j]), int(g[j, i])
            if a == 0 and b == 0:
                continue
            if a == -1 and b == 1:
                edges.append(StaticEdge(node_names[i], node_names[j], EdgeType.DIRECTED, "-->"))
            elif a == 1 and b == -1:
                edges.append(StaticEdge(node_names[j], node_names[i], EdgeType.DIRECTED, "-->"))
            elif a == -1 and b == -1:
                edges.append(StaticEdge(node_names[i], node_names[j], EdgeType.UNORIENTED, "---"))
            elif a == 1 and b == 1:
                edges.append(StaticEdge(node_names[i], node_names[j], EdgeType.BIDIRECTED, "<->"))
            else:
                edges.append(StaticEdge(node_names[i], node_names[j], EdgeType.PARTIAL, f"{a},{b}"))
    return StaticGraph(tuple(node_names), tuple(edges))
