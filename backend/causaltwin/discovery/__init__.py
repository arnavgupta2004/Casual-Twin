"""Observational causal discovery on CausalTwin telemetry.

This package sees only observed telemetry. It must never import the
simulator (equations, parameters, ground-truth graph) or the evaluation
package; scoring against ground truth happens in :mod:`causaltwin.evaluation`
after discovery has produced its output.
"""

from causaltwin.discovery.base import METHODS, discover
from causaltwin.discovery.config import (
    DISCOVERY_VARIABLES,
    EXCLUDED_OUTCOME_COLUMNS,
    METADATA_COLUMNS,
    PCMCIPlusConfig,
    PreprocessingConfig,
    StaticBaselineConfig,
)
from causaltwin.discovery.data_adapter import EpisodeData, TelemetryValidationError, prepare_episodes
from causaltwin.discovery.result_schemas import (
    DiscoveryResult,
    EdgeType,
    StaticEdge,
    StaticGraph,
    TimeSeriesEdge,
    TimeSeriesGraph,
)

__all__ = [
    "DISCOVERY_VARIABLES",
    "EXCLUDED_OUTCOME_COLUMNS",
    "METADATA_COLUMNS",
    "METHODS",
    "DiscoveryResult",
    "EdgeType",
    "EpisodeData",
    "PCMCIPlusConfig",
    "PreprocessingConfig",
    "StaticBaselineConfig",
    "StaticEdge",
    "StaticGraph",
    "TelemetryValidationError",
    "TimeSeriesEdge",
    "TimeSeriesGraph",
    "discover",
    "prepare_episodes",
]
