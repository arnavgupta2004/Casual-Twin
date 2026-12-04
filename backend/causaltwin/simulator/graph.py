"""Ground-truth causal graph derived from the structural equations.

The graph is generated from the mechanism registry rather than written by
hand, so it cannot drift from the executed equations.

EVALUATION ONLY: the ground-truth graph exists to benchmark causal discovery
and to check intervention semantics. Causal-discovery code must never read
it (or ``data/metadata/ground_truth_dag.json``) as an input.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from causaltwin.simulator.structural_equations import MECHANISMS
from causaltwin.simulator.variables import VARIABLE_INDEX, VARIABLE_NAMES

GROUND_TRUTH_WARNING = (
    "EVALUATION ONLY. This ground-truth graph is known because the data are synthetic. "
    "It must not be used as an input, prior or constraint by causal-discovery algorithms; "
    "use it only to score their output and to validate intervention semantics."
)


@dataclass(frozen=True)
class CausalEdge:
    """A directed edge ``source[t - lag] -> target[t]``."""

    source: str
    target: str
    lag: int

    @property
    def is_autoregressive(self) -> bool:
        """True for a variable's dependence on its own previous value."""
        return self.source == self.target


def ground_truth_edges() -> tuple[CausalEdge, ...]:
    """All edges of the time-unrolled (window) causal graph, lag 0 and lag 1."""
    edges: list[CausalEdge] = []
    for mechanism in MECHANISMS:
        edges.extend(CausalEdge(parent, mechanism.name, 0) for parent in mechanism.parents)
        edges.extend(CausalEdge(parent, mechanism.name, 1) for parent in mechanism.lagged_parents)
    return tuple(edges)


def contemporaneous_edges() -> tuple[CausalEdge, ...]:
    """Edges acting within a timestep (lag 0)."""
    return tuple(e for e in ground_truth_edges() if e.lag == 0)


def lagged_edges(include_autoregressive: bool = True) -> tuple[CausalEdge, ...]:
    """Edges acting across one timestep (lag 1)."""
    return tuple(
        e for e in ground_truth_edges()
        if e.lag == 1 and (include_autoregressive or not e.is_autoregressive)
    )


def summary_graph_edges() -> tuple[tuple[str, str], ...]:
    """Edges of the summary graph: ``X -> Y`` if ``X`` causes ``Y`` at any lag (no self loops).

    The summary graph may contain cycles (e.g. the cooling feedback loop
    ``coolant_command -> effective_coolant_flow -> outlet_temperature -> coolant_command``)
    even though the time-unrolled graph is acyclic.
    """
    seen: dict[tuple[str, str], None] = {}
    for edge in ground_truth_edges():
        if not edge.is_autoregressive:
            seen[(edge.source, edge.target)] = None
    return tuple(seen)


def descendants(variable: str) -> frozenset[str]:
    """Variables that an intervention on ``variable`` can affect at some later or equal time.

    Computed as reachability in the summary graph (all lags), which equals the
    set of time-unrolled descendants over a long enough horizon. ``variable``
    itself is excluded.
    """
    if variable not in VARIABLE_INDEX:
        raise KeyError(f"Unknown variable '{variable}'")
    children: dict[str, set[str]] = {name: set() for name in VARIABLE_NAMES}
    for source, target in summary_graph_edges():
        children[source].add(target)
    reached: set[str] = set()
    queue: deque[str] = deque(children[variable])
    while queue:
        node = queue.popleft()
        if node in reached:
            continue
        reached.add(node)
        queue.extend(children[node] - reached)
    reached.discard(variable)
    return frozenset(reached)


def feedback_variables() -> tuple[str, ...]:
    """Variables lying on a cycle of the summary graph (i.e. that can influence themselves)."""
    children: dict[str, set[str]] = {name: set() for name in VARIABLE_NAMES}
    for source, target in summary_graph_edges():
        children[source].add(target)
    on_cycle = []
    for name in VARIABLE_NAMES:
        if any(name in descendants(child) or child == name for child in children[name]):
            on_cycle.append(name)
    return tuple(on_cycle)


def contemporaneous_is_acyclic() -> bool:
    """Kahn's algorithm on the lag-0 graph."""
    indegree = {name: 0 for name in VARIABLE_NAMES}
    children: dict[str, list[str]] = {name: [] for name in VARIABLE_NAMES}
    for edge in contemporaneous_edges():
        indegree[edge.target] += 1
        children[edge.source].append(edge.target)
    queue = deque(n for n, d in indegree.items() if d == 0)
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    return visited == len(VARIABLE_NAMES)


def ground_truth_document() -> dict[str, Any]:
    """Serializable ground-truth description written to ``ground_truth_dag.json``."""
    return {
        "name": "causaltwin-compressor-cooling-loop",
        "version": 1,
        "warning": GROUND_TRUTH_WARNING,
        "time_resolution": "1 timestep = 1 minute",
        "edge_semantics": "source[t - lag] -> target[t]; lag 0 = contemporaneous, lag 1 = previous step",
        "nodes": [
            {
                "name": name,
                "unit": VARIABLE_INDEX[name].unit,
                "role": VARIABLE_INDEX[name].role.value,
                "subsystem": VARIABLE_INDEX[name].subsystem,
            }
            for name in VARIABLE_NAMES
        ],
        "contemporaneous_edges": [
            {"source": e.source, "target": e.target, "lag": 0} for e in contemporaneous_edges()
        ],
        "lagged_edges": [
            {"source": e.source, "target": e.target, "lag": 1, "autoregressive": e.is_autoregressive}
            for e in lagged_edges()
        ],
        "summary_graph_edges": [{"source": s, "target": t} for s, t in summary_graph_edges()],
        "exogenous_context_inputs": {
            m.name: list(m.context_inputs) for m in MECHANISMS if m.context_inputs
        },
        "properties": {
            "contemporaneous_graph_acyclic": contemporaneous_is_acyclic(),
            "variables_on_summary_feedback_cycles": list(feedback_variables()),
        },
    }


def write_ground_truth(path: Path) -> Path:
    """Write the ground-truth document to ``path`` as pretty-printed JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ground_truth_document(), indent=2) + "\n", encoding="utf-8")
    return path
