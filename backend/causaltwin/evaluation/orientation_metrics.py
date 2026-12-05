"""Orientation scoring for contemporaneous (or static) adjacencies that were correctly found.

Every true-positive adjacency gets exactly one status:

* ``correct``     directed the same way as the truth
* ``reversed``    directed the opposite way
* ``unoriented``  adjacency found, direction left open (``o-o`` / ``---``)
* ``conflicting`` orientation rules disagreed (``x-x``)
* ``bidirected``  ``<->`` (causal-learn)
* ``partial``     any other partially oriented mark

Unresolved statuses (unoriented / conflicting / bidirected / partial) are
*not* counted as wrong orientations. They reduce **coverage**, not
**accuracy**:

* orientation coverage = (correct + reversed) / true-positive adjacencies
* orientation accuracy = correct / (correct + reversed)   (undefined if nothing is oriented)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from causaltwin.discovery.result_schemas import EdgeType

UNRESOLVED_STATUSES = ("unoriented", "conflicting", "bidirected", "partial")


def orientation_status(true_direction: tuple[str, str], edge_type: EdgeType, predicted: tuple[str, str]) -> str:
    """Status of a predicted adjacency whose skeleton matches a true directed edge."""
    if edge_type is EdgeType.DIRECTED:
        return "correct" if predicted == true_direction else "reversed"
    return {
        EdgeType.UNORIENTED: "unoriented",
        EdgeType.CONFLICTING: "conflicting",
        EdgeType.BIDIRECTED: "bidirected",
        EdgeType.PARTIAL: "partial",
    }[edge_type]


@dataclass(frozen=True)
class OrientationSummary:
    true_positive_adjacencies: int
    correct: int
    reversed: int
    unoriented: int
    conflicting: int
    bidirected: int
    partial: int

    @property
    def oriented(self) -> int:
        return self.correct + self.reversed

    @property
    def unresolved(self) -> int:
        return self.unoriented + self.conflicting + self.bidirected + self.partial

    @property
    def coverage(self) -> float | None:
        tp = self.true_positive_adjacencies
        return None if tp == 0 else self.oriented / tp

    @property
    def accuracy(self) -> float | None:
        return None if self.oriented == 0 else self.correct / self.oriented

    def to_dict(self) -> dict[str, Any]:
        return {
            "tp_adjacencies": self.true_positive_adjacencies,
            "oriented_correct": self.correct,
            "oriented_reversed": self.reversed,
            "unoriented": self.unoriented,
            "conflicting": self.conflicting,
            "bidirected": self.bidirected,
            "partial": self.partial,
            "unresolved": self.unresolved,
            "orientation_coverage": self.coverage,
            "orientation_accuracy": self.accuracy,
        }


def summarise_orientations(statuses: list[str]) -> OrientationSummary:
    c = Counter(statuses)
    unknown = set(c) - {"correct", "reversed", *UNRESOLVED_STATUSES}
    if unknown:
        raise ValueError(f"unknown orientation statuses {unknown}")
    return OrientationSummary(len(statuses), c["correct"], c["reversed"], c["unoriented"],
                              c["conflicting"], c["bidirected"], c["partial"])
