"""Reference graphs for scoring discovery output (EVALUATION ONLY).

The reference is the Phase 1 ground truth induced on the 14 discovery
variables. Removing ``failure_risk`` and ``failure_event`` cannot create
hidden confounding among the remaining variables because both are sinks
(neither has a child among the 14), so the induced graph is the correct
target for causally sufficient discovery on the 14 channels.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from causaltwin.discovery.config import DISCOVERY_VARIABLES
from causaltwin.discovery.static_baselines import CURR, PREV

EXPECTED_CONTEMPORANEOUS = 19
EXPECTED_LAGGED = 11
EXPECTED_TWO_SLICE = 2 * EXPECTED_CONTEMPORANEOUS + EXPECTED_LAGGED  # 49


@dataclass(frozen=True)
class ReferenceGraph:
    """Ground truth restricted to ``var_names``: directed edges by lag."""

    var_names: tuple[str, ...]
    contemporaneous: frozenset[tuple[str, str]]
    lagged: dict[int, frozenset[tuple[str, str]]]

    @property
    def max_lag(self) -> int:
        return max((lag for lag, e in self.lagged.items() if e), default=0)

    def edges_at_lag(self, lag: int) -> frozenset[tuple[str, str]]:
        if lag == 0:
            return self.contemporaneous
        return self.lagged.get(lag, frozenset())

    def contemporaneous_skeleton(self) -> frozenset[tuple[str, str]]:
        return frozenset(tuple(sorted(e)) for e in self.contemporaneous)  # type: ignore[misc]

    def to_dict(self) -> dict[str, Any]:
        return {
            "var_names": list(self.var_names),
            "contemporaneous": sorted(map(list, self.contemporaneous)),
            "lagged": {str(k): sorted(map(list, v)) for k, v in self.lagged.items()},
        }


def _document_from_registry() -> dict[str, Any]:
    from causaltwin.simulator.graph import ground_truth_document

    return ground_truth_document()


def load_ground_truth_document(path: Path | None = None) -> dict[str, Any]:
    """The Phase 1 ground-truth document, from ``path`` or generated from the equation registry."""
    if path is None:
        return _document_from_registry()
    return json.loads(Path(path).read_text(encoding="utf-8"))


def induced_reference(
    variables: Sequence[str] = DISCOVERY_VARIABLES,
    document: dict[str, Any] | None = None,
    validate_counts: bool = True,
) -> ReferenceGraph:
    """Ground truth induced on ``variables`` (default: the 14 discovery variables)."""
    doc = document if document is not None else load_ground_truth_document()
    keep = set(variables)
    contemp = frozenset(
        (e["source"], e["target"]) for e in doc["contemporaneous_edges"]
        if e["source"] in keep and e["target"] in keep
    )
    lagged: dict[int, set[tuple[str, str]]] = {}
    for e in doc["lagged_edges"]:
        if e["source"] in keep and e["target"] in keep:
            lagged.setdefault(int(e["lag"]), set()).add((e["source"], e["target"]))
    ref = ReferenceGraph(tuple(variables), contemp, {k: frozenset(v) for k, v in lagged.items()})
    if validate_counts and tuple(variables) == DISCOVERY_VARIABLES:
        n_lag = sum(len(v) for v in ref.lagged.values())
        if len(contemp) != EXPECTED_CONTEMPORANEOUS or n_lag != EXPECTED_LAGGED or ref.max_lag != 1:
            raise AssertionError(
                f"induced ground truth has {len(contemp)} contemporaneous / {n_lag} lagged edges "
                f"(max lag {ref.max_lag}); expected {EXPECTED_CONTEMPORANEOUS}/{EXPECTED_LAGGED} at lag 1"
            )
    return ref


def two_slice_reference(ref: ReferenceGraph) -> frozenset[tuple[str, str]]:
    """Directed edges of the two-slice ``(t-1, t)`` unrolled graph (49 for the 14-variable model).

    * contemporaneous edges inside the ``t-1`` slice,
    * contemporaneous edges inside the ``t`` slice,
    * lag-1 edges from the ``t-1`` slice to the ``t`` slice.
    """
    if ref.max_lag > 1:
        raise ValueError("two-slice reference requires a first-order model")
    edges = set()
    for s, t in ref.contemporaneous:
        edges.add((f"{s}{PREV}", f"{t}{PREV}"))
        edges.add((f"{s}{CURR}", f"{t}{CURR}"))
    for s, t in ref.edges_at_lag(1):
        edges.add((f"{s}{PREV}", f"{t}{CURR}"))
    return frozenset(edges)


def two_slice_block(node_a: str, node_b: str) -> str:
    """Which block an (unordered) two-slice node pair belongs to."""
    a_prev, b_prev = node_a.endswith(PREV), node_b.endswith(PREV)
    if a_prev and b_prev:
        return "previous_slice"
    if not a_prev and not b_prev:
        return "current_slice"
    return "cross_slice"
