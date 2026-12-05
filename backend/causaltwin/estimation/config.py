"""Configuration of the Phase 3 interventional evidence experiments.

Every experiment is defined by a frozen dataclass so it can be logged in
``run_metadata.json`` and reproduced exactly. Nothing here is derived from the
ground-truth graph: the intervention levels come from a separate calibration
dataset (:mod:`causaltwin.estimation.response_studies`), and the variable list
is the same 14 continuous channels Phase 2 used for discovery.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from causaltwin.discovery.config import DISCOVERY_VARIABLES
from causaltwin.simulator.scenarios import ScenarioName

SCENARIOS: tuple[str, ...] = tuple(s.value for s in ScenarioName)

#: Variables that may be the source of a pulse intervention (the 14 continuous channels).
SOURCE_VARIABLES: tuple[str, ...] = DISCOVERY_VARIABLES

#: Variables measured as responses: the 14 channels plus the downstream outcome ``failure_risk``.
#: ``failure_event`` is excluded (a sampled binary indicator, not a state).
RESPONSE_VARIABLES: tuple[str, ...] = (*DISCOVERY_VARIABLES, "failure_risk")

#: Never allowed as intervention sources.
EXCLUDED_SOURCES: tuple[str, ...] = ("failure_risk", "failure_event")

DEFAULT_HORIZONS: tuple[int, ...] = (0, 1, 2, 5, 15, 30, 60)

DataView = Literal["latent", "observed"]


@dataclass(frozen=True)
class CalibrationConfig:
    """Where the low/high pulse levels come from.

    Levels are scenario-specific quantiles of the *observed* telemetry of a
    calibration dataset that is simulated with its own seed and never reused
    for estimation.
    """

    seed: int = 7001
    episodes_per_scenario: int = 20
    low_quantile: float = 0.20
    high_quantile: float = 0.80
    n_steps: int = 720


@dataclass(frozen=True)
class PulseStudyConfig:
    """One-step pulse experiment: ``do(X = low)`` versus ``do(X = high)`` on the same episodes."""

    seed: int = 2026
    episodes_per_scenario: int = 50
    onset: int = 360
    duration: int = 1
    horizons: tuple[int, ...] = DEFAULT_HORIZONS
    sources: tuple[str, ...] = SOURCE_VARIABLES
    responses: tuple[str, ...] = RESPONSE_VARIABLES
    scenarios: tuple[str, ...] = SCENARIOS
    views: tuple[DataView, ...] = ("latent", "observed")
    n_steps: int = 720
    calibration: CalibrationConfig = field(default_factory=CalibrationConfig)

    def __post_init__(self) -> None:
        bad = set(self.sources) & set(EXCLUDED_SOURCES)
        if bad:
            raise ValueError(f"{sorted(bad)} cannot be intervention sources")
        unknown = set(self.sources) - set(SOURCE_VARIABLES)
        if unknown:
            raise ValueError(f"unknown source variables {sorted(unknown)}")
        if self.duration < 1:
            raise ValueError("duration must be >= 1 step")
        if not self.horizons or min(self.horizons) < 0:
            raise ValueError("horizons must be non-negative")
        if self.onset + max(self.horizons) >= self.n_steps:
            raise ValueError(f"onset {self.onset} + horizon {max(self.horizons)} exceeds the episode")
        if self.seed == self.calibration.seed:
            raise ValueError("estimation and calibration must use different seeds")


@dataclass(frozen=True)
class ActionStudyConfig:
    """Sustained action templates, each compared with its own paired baseline."""

    seed: int = 3030
    episodes_per_scenario: int = 30
    onset: int = 360
    evaluation_start: int = 360
    evaluation_end: int = 720
    n_steps: int = 720
    scenarios: tuple[str, ...] = SCENARIOS
    action_ids: tuple[str, ...] | None = None  # None = every template


@dataclass(frozen=True)
class InferenceConfig:
    """Episode-level inference settings."""

    confidence: float = 0.95
    bootstrap_replicates: int = 1000
    bootstrap_seed: int = 4040
    fdr_alpha: float = 0.05
    #: Smallest |standardized response| (response / scenario SD of the target) treated as material.
    materiality_threshold: float = 0.02

    def __post_init__(self) -> None:
        if not 0.5 < self.confidence < 1:
            raise ValueError("confidence must be in (0.5, 1)")
        if self.bootstrap_replicates < 100:
            raise ValueError("use at least 100 bootstrap replicates")


@dataclass(frozen=True)
class AssociationConfig:
    """Observational telemetry used for the correlation-versus-intervention comparison."""

    seed: int = 5050
    episodes_per_scenario: int = 20
    n_steps: int = 720
    #: Sustained-contrast experiment (do(X=q80) vs do(X=q20) from ``onset`` to the end).
    sustained_seed: int = 6060
    sustained_episodes_per_scenario: int = 30
    onset: int = 360


#: Pairs studied in the correlation-versus-intervention report (both directions are tested).
ASSOCIATION_PAIRS: tuple[tuple[str, str], ...] = (
    ("coolant_command", "outlet_temperature"),
    ("vibration", "bearing_temperature"),
    ("motor_current", "vibration"),
    ("bearing_wear", "vibration"),
    ("operating_load", "heat_generation"),
)


def config_to_dict(cfg: Any) -> dict[str, Any]:
    """JSON-friendly dict of a config dataclass."""
    return asdict(cfg)
