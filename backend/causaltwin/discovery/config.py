"""Configuration for observational causal discovery.

This module, like the rest of :mod:`causaltwin.discovery`, deliberately knows
nothing about the simulator's equations, parameters or ground-truth graph. The
variable list below is a *measurement* choice (which sensor channels to
analyse), not structural knowledge.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

#: The 14 continuous physical/operational channels analysed by discovery, in a fixed order.
DISCOVERY_VARIABLES: tuple[str, ...] = (
    "ambient_temperature",
    "operating_load",
    "coolant_command",
    "pump_efficiency",
    "blockage_index",
    "bearing_wear",
    "inlet_temperature",
    "motor_current",
    "heat_generation",
    "effective_coolant_flow",
    "coolant_pressure",
    "outlet_temperature",
    "vibration",
    "bearing_temperature",
)

#: Outcome columns that are never discovery features.
#: ``failure_risk`` is a deterministic function of hidden state, not a measured sensor;
#: ``failure_event`` is binary and unsuited to continuous CI tests.
EXCLUDED_OUTCOME_COLUMNS: tuple[str, ...] = ("failure_risk", "failure_event")

#: Bookkeeping columns. ``scenario`` may be used to *group* data, never as a feature.
METADATA_COLUMNS: tuple[str, ...] = ("episode_id", "scenario", "timestep", "time_minutes")

FDRMethod = Literal["none", "fdr_bh"]
Scaling = Literal["pooled_zscore", "none"]
Transform = Literal["levels", "first_difference"]


@dataclass(frozen=True)
class PreprocessingConfig:
    """How telemetry is turned into analysis arrays.

    Attributes:
        scaling: ``pooled_zscore`` standardises each variable with one mean/SD
            computed over *all* analysed episodes jointly. Per-episode scaling is
            deliberately not offered: it would erase between-episode differences
            (e.g. a heavily fouled exchanger vs a clean one), which carry causal
            information. Z-scoring is an affine map per variable, so partial
            correlations, and therefore ParCorr results, are unchanged by it; it
            only conditions the numerics (and GP kernels for GPDC).
        transform: ``levels`` (default) analyses the measured values.
            ``first_difference`` analyses ``x_t - x_{t-1}`` within each episode;
            this changes the causal question (it targets relations between
            changes) and is only offered as a separate sensitivity experiment.
        expected_steps: Required episode length (``None`` accepts any length).
        window: Optional ``(start, stop)`` timestep window applied per episode,
            keeping each episode contiguous.
    """

    scaling: Scaling = "pooled_zscore"
    transform: Transform = "levels"
    expected_steps: int | None = 720
    window: tuple[int, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PCMCIPlusConfig:
    """Hyperparameters of PCMCI+.

    Attributes:
        test: Conditional-independence test, ``parcorr`` (linear) or ``gpdc`` (nonlinear).
        tau_min, tau_max: Lag range searched. ``tau_min = 0`` includes contemporaneous links.
        pc_alpha: Significance level of the PC/MCI tests.
        fdr_method: ``fdr_bh`` applies Benjamini-Hochberg across every tested
            (lagged and contemporaneous) link after PCMCI+ has run and removes
            adjacencies whose q-value exceeds ``fdr_alpha`` (see methodology doc).
            ``none`` keeps the native PCMCI+ graph.
        fdr_alpha: q-value threshold (defaults to ``pc_alpha``).
        contemp_collider_rule: Tigramite collider rule; ``majority`` with conflict
            resolution makes PCMCI+ order-independent.
        max_conds_dim: Optional cap on conditioning-set size (``None`` = no cap).
        gpdc_max_samples: Refuse GPDC runs larger than this many time points in total.
        cmiknn_max_samples: Refuse CMIknn runs larger than this (pilot diagnostic only).
        cmiknn_shuffle_neighbors / cmiknn_sig_samples / cmiknn_knn: CMIknn local-shuffle test settings.
    """

    test: Literal["parcorr", "gpdc", "cmiknn"] = "parcorr"
    tau_min: int = 0
    tau_max: int = 1
    pc_alpha: float = 0.01
    fdr_method: FDRMethod = "fdr_bh"
    fdr_alpha: float | None = None
    contemp_collider_rule: Literal["majority", "conservative", "none"] = "majority"
    conflict_resolution: bool = True
    max_conds_dim: int | None = None
    seed: int = 42
    gpdc_max_samples: int = 2500
    cmiknn_max_samples: int = 1200
    cmiknn_shuffle_neighbors: int = 5
    cmiknn_sig_samples: int = 200
    cmiknn_knn: float = 0.1
    cmiknn_sig_blocklength: int = 10
    cmiknn_null_fit: str | None = "normal"

    def __post_init__(self) -> None:
        if not 0 <= self.tau_min <= self.tau_max:
            raise ValueError("require 0 <= tau_min <= tau_max")
        if not 0.0 < self.pc_alpha < 1.0:
            raise ValueError("pc_alpha must lie in (0, 1)")
        if self.fdr_method not in ("none", "fdr_bh"):
            raise ValueError("fdr_method must be 'none' or 'fdr_bh'")

    @property
    def effective_fdr_alpha(self) -> float:
        return self.pc_alpha if self.fdr_alpha is None else self.fdr_alpha

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StaticBaselineConfig:
    """Two-slice (t-1, t) static baselines from causal-learn.

    Attributes:
        method: ``pc`` (Fisher-z) or ``ges`` (Gaussian BIC).
        transition_step: Timestep ``t`` whose transition ``(t-1, t)`` is taken from
            every episode (one transition per independent episode).
        alpha: Fisher-z significance level for PC.
        temporal_tiers: For PC, forbid edges from the ``t`` slice into the ``t-1``
            slice (time order is known from the clock, not from the ground truth).
            causal-learn's GES has no background-knowledge interface, so GES never
            uses it.
    """

    method: Literal["pc", "ges"] = "pc"
    transition_step: int = 360
    alpha: float = 0.01
    temporal_tiers: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DiscoveryRunSpec:
    """Everything needed to reproduce one discovery run (stored in run metadata)."""

    method: str
    preprocessing: PreprocessingConfig = field(default_factory=PreprocessingConfig)
    pcmci: PCMCIPlusConfig | None = None
    static: StaticBaselineConfig | None = None
    variables: tuple[str, ...] = DISCOVERY_VARIABLES

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "variables": list(self.variables),
            "preprocessing": self.preprocessing.to_dict(),
            "pcmci": None if self.pcmci is None else self.pcmci.to_dict(),
            "static": None if self.static is None else self.static.to_dict(),
        }
