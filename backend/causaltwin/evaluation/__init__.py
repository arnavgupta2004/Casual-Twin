"""Scoring of discovery output against the known synthetic ground truth (EVALUATION ONLY).

This package may read the ground-truth graph; :mod:`causaltwin.discovery`
may not import this package.
"""

from causaltwin.evaluation.graph_metrics import (
    contemporaneous_metrics,
    evaluate_time_series,
    evaluate_two_slice,
    lagged_metrics,
)
from causaltwin.evaluation.ground_truth import (
    EXPECTED_CONTEMPORANEOUS,
    EXPECTED_LAGGED,
    EXPECTED_TWO_SLICE,
    ReferenceGraph,
    induced_reference,
    two_slice_reference,
)

__all__ = [
    "EXPECTED_CONTEMPORANEOUS",
    "EXPECTED_LAGGED",
    "EXPECTED_TWO_SLICE",
    "ReferenceGraph",
    "contemporaneous_metrics",
    "evaluate_time_series",
    "evaluate_two_slice",
    "induced_reference",
    "lagged_metrics",
    "two_slice_reference",
]
