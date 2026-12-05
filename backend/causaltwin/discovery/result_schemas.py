"""Typed containers for discovery output.

Edge marks are preserved exactly as the algorithm returned them; the
``edge_type`` field is only a classification of that mark:

* ``directed``     ``-->``: oriented (lagged links are always oriented by time order)
* ``unoriented``   ``o-o`` (Tigramite) or ``---`` (causal-learn): adjacency found,
  direction not identifiable from the Markov equivalence class
* ``conflicting``  ``x-x``: orientation rules disagreed
* ``bidirected``   ``<->``: causal-learn's mark for a conflict / latent-confounding signal
* ``partial``      any other mark with one end oriented (e.g. ``o->``)

An unoriented or conflicting edge is *not* a wrongly oriented edge; the
evaluation module scores them separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import numpy as np


class EdgeType(str, Enum):
    DIRECTED = "directed"
    UNORIENTED = "unoriented"
    CONFLICTING = "conflicting"
    BIDIRECTED = "bidirected"
    PARTIAL = "partial"


@dataclass(frozen=True)
class TimeSeriesEdge:
    """A link between ``source`` at ``t - lag`` and ``target`` at ``t``.

    For non-directed contemporaneous links ``source``/``target`` are in variable
    order and carry no directional meaning.
    """

    source: str
    target: str
    lag: int
    edge_type: EdgeType
    mark: str
    statistic: float | None = None
    p_value: float | None = None
    q_value: float | None = None

    @property
    def is_directed(self) -> bool:
        return self.edge_type is EdgeType.DIRECTED

    def adjacency_key(self) -> tuple[str, str, int]:
        """Orientation-free key: lagged links keep direction, contemporaneous ones are sorted."""
        if self.lag == 0:
            a, b = sorted((self.source, self.target))
            return (a, b, 0)
        return (self.source, self.target, self.lag)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "lag": self.lag,
            "edge_type": self.edge_type.value,
            "mark": self.mark,
            "statistic": self.statistic,
            "p_value": self.p_value,
            "q_value": self.q_value,
        }


@dataclass(frozen=True)
class TimeSeriesGraph:
    """A (partially) oriented time-series graph over ``var_names`` and lags ``tau_min..tau_max``."""

    var_names: tuple[str, ...]
    tau_min: int
    tau_max: int
    edges: tuple[TimeSeriesEdge, ...]

    def edges_at_lag(self, lag: int) -> tuple[TimeSeriesEdge, ...]:
        return tuple(e for e in self.edges if e.lag == lag)

    def adjacency_keys(self, lag: int | None = None) -> set[tuple[str, str, int]]:
        return {e.adjacency_key() for e in self.edges if lag is None or e.lag == lag}

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {"total": len(self.edges)}
        for lag in range(self.tau_min, self.tau_max + 1):
            at = self.edges_at_lag(lag)
            out[f"lag{lag}"] = len(at)
            for kind in EdgeType:
                n = sum(e.edge_type is kind for e in at)
                if n:
                    out[f"lag{lag}_{kind.value}"] = n
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "var_names": list(self.var_names),
            "tau_min": self.tau_min,
            "tau_max": self.tau_max,
            "edge_semantics": "source[t - lag] -> target[t]; non-directed lag-0 edges carry no direction",
            "counts": self.counts(),
            "edges": [e.to_dict() for e in self.edges],
        }


@dataclass(frozen=True)
class StaticEdge:
    """Edge of a static (non-temporal) mixed graph between two named nodes."""

    node_a: str
    node_b: str
    edge_type: EdgeType
    mark: str

    def adjacency_key(self) -> tuple[str, str]:
        a, b = sorted((self.node_a, self.node_b))
        return (a, b)

    def to_dict(self) -> dict[str, Any]:
        return {"node_a": self.node_a, "node_b": self.node_b, "edge_type": self.edge_type.value, "mark": self.mark}


@dataclass(frozen=True)
class StaticGraph:
    """Output of PC/GES on two-slice samples. ``node_a -> node_b`` when directed."""

    node_names: tuple[str, ...]
    edges: tuple[StaticEdge, ...]

    def counts(self) -> dict[str, int]:
        out = {"total": len(self.edges)}
        for kind in EdgeType:
            n = sum(e.edge_type is kind for e in self.edges)
            if n:
                out[kind.value] = n
        return out

    def to_dict(self) -> dict[str, Any]:
        return {"node_names": list(self.node_names), "counts": self.counts(),
                "edges": [e.to_dict() for e in self.edges]}


@dataclass
class DiscoveryResult:
    """One discovery run: the graph, the raw algorithm output and full provenance.

    ``raw`` keeps the algorithm's own arrays (Tigramite ``graph``/``val_matrix``/
    ``p_matrix``, or causal-learn's adjacency matrix) so nothing is lost by parsing.
    ``unpruned_graph`` is the native PCMCI+ graph before FDR pruning.
    """

    method: str
    graph: TimeSeriesGraph | StaticGraph
    runtime_seconds: float
    n_episodes: int
    total_samples: int
    config: dict[str, Any]
    raw: dict[str, np.ndarray] = field(default_factory=dict)
    unpruned_graph: TimeSeriesGraph | None = None
    link_tests: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
