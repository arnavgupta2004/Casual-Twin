"""Configuration of the Phase 4 decision engine.

Every threshold that can change a recommendation is declared here, before any
experiment is run, and is written to ``run_metadata.json``. Nothing here comes
from the ground-truth graph.

Values that are *policy choices* (not facts about the plant) are marked as such.
There are no default costs, economic weights, scenario probabilities or
real-world operating limits anywhere in this package.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from causaltwin.estimation.action_catalog import ACTIONS
from causaltwin.estimation.config import SCENARIOS
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS

ACTION_IDS: tuple[str, ...] = tuple(a.action_id for a in ACTIONS)
NO_INTERVENTION = "NO_INTERVENTION"

#: Seeds already used by Phase 3; confirmatory experiments must not reuse them.
PHASE3_SEEDS: frozenset[int] = frozenset({7001, 2026, 3030, 5050, 6060, 4040, 3026})

VALIDITY_STATEMENT = (
    "Result is conditional on the CausalTwin synthetic structural causal model. It is not an engineering "
    "safety certification or a guarantee of real-world operational benefit."
)
SEARCH_SCOPE_STATEMENT = (
    "The engine selects the best of the seven tested action templates (plus no intervention). It does not "
    "search a continuous action space, so the selected action is not claimed to be globally optimal."
)

# ---------------------------------------------------------------------------------------------
# Evidence-package hygiene
# ---------------------------------------------------------------------------------------------

#: Phase 3 files the optimizer reads.
PHASE3_INPUT_FILES: tuple[str, ...] = (
    "action_effects.csv",
    "action_effects_per_episode.csv",
    "action_downstream_changes.csv",
    "scenario_heterogeneity.csv",
    "candidate_edge_audit.csv",
    "per_scenario_edge_votes.csv",
    "run_metadata.json",
)
#: The response matrix may be the full CSV or the committed compact latent copy.
RESPONSE_MATRIX_FILES: tuple[str, ...] = (
    "interventional_response_matrix.csv",
    "interventional_response_matrix_latent.csv.gz",
)
#: Evaluation-only files (synthetic ground truth). Never opened by this package.
FORBIDDEN_INPUT_FILES: frozenset[str] = frozenset({
    "candidate_edge_audit_reference_validation.csv",
    "evaluation_summary.json",
    "ground_truth_dag.json",
})
#: Columns that would carry ground-truth information; their presence makes an input invalid.
FORBIDDEN_COLUMNS: frozenset[str] = frozenset({
    "reference_relation", "reference_direct_edge", "reference_path_exists",
    "direct_edge_confirmed_by_reference", "indirect_path_confirmed_by_reference", "candidate_finding",
    "phase2_adjacency_in_reference", "in_ground_truth", "true_direction", "evaluation_only_columns",
})


# ---------------------------------------------------------------------------------------------
# Experiments
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ExperimentConfig:
    """Independent screening and confirmation experiments (all seven actions, five scenarios)."""

    screening_seed: int = 9090
    screening_episodes: int = 100
    confirmation_seed: int = 9191
    confirmation_episodes: int = 400
    bootstrap_seed: int = 9292
    bootstrap_replicates: int = 2000
    confidence: float = 0.95
    onset: int = 360
    evaluation_end: int = 720
    scenarios: tuple[str, ...] = SCENARIOS
    action_ids: tuple[str, ...] = ACTION_IDS
    run_confirmation: bool = True
    #: Simulation chunk size (episodes per call); bounds memory. Chunk k uses a seed derived from (seed, k).
    chunk_episodes: int = 400

    def __post_init__(self) -> None:
        seeds = (self.screening_seed, self.confirmation_seed, self.bootstrap_seed)
        if len(set(seeds)) != 3:
            raise ValueError("screening, confirmation and bootstrap seeds must differ")
        reused = set(seeds) & PHASE3_SEEDS
        if reused:
            raise ValueError(f"seeds {sorted(reused)} were used by Phase 3; confirmatory runs need new seeds")
        if self.screening_episodes < 2 or self.confirmation_episodes < 2:
            raise ValueError("experiments need at least 2 episodes")
        if self.bootstrap_replicates < 200:
            raise ValueError("use at least 200 bootstrap replicates")
        if not 0.5 < self.confidence < 1:
            raise ValueError("confidence must be in (0.5, 1)")
        unknown = set(self.scenarios) - set(SCENARIOS)
        if unknown:
            raise ValueError(f"unknown scenarios {sorted(unknown)}")
        unknown_a = set(self.action_ids) - set(ACTION_IDS)
        if unknown_a:
            raise ValueError(f"unknown actions {sorted(unknown_a)}")


# ---------------------------------------------------------------------------------------------
# Reliability diagnostics (pre-declared; drive the adaptive confirmation step)
# ---------------------------------------------------------------------------------------------

#: Phase 3 interval coverage of nominal 95% intervals, by scenario (docs/causal_effect_results.md §4).
#: Coverage was measured against an independent 400-episode simulation, not against the ground-truth graph.
PHASE3_DOCUMENTED_COVERAGE: dict[str, float] = {
    "NORMAL_OPERATION": 0.946, "COOLING_BLOCKAGE": 0.696, "PUMP_DEGRADATION": 0.961,
    "BEARING_WEAR": 0.886, "OVERLOAD_CONDITION": 0.884,
}


@dataclass(frozen=True)
class ReliabilityThresholds:
    """Rules that flag an action-scenario estimate as less reliable."""

    min_episodes: int = 30
    #: Excess kurtosis above which paired differences are called heavy-tailed (same value as Phase 3).
    heavy_tail_excess_kurtosis: float = 5.0
    heavy_tail_abs_skewness: float = 2.0
    #: Fraction of exactly-zero paired differences (strictly below 1) that counts as zero inflation.
    zero_inflation_fraction: float = 0.05
    #: Largest endpoint difference between t and bootstrap intervals, in standard errors.
    max_t_bootstrap_disagreement_se: float = 0.5
    #: Envelope width (absolute risk units) above which an interval is called wide.
    wide_interval_width: float = 0.10
    #: Scenarios whose Phase 3 interval coverage fell below this are flagged.
    min_documented_coverage: float = 0.90
    documented_coverage: dict[str, float] = field(default_factory=lambda: dict(PHASE3_DOCUMENTED_COVERAGE))


# ---------------------------------------------------------------------------------------------
# Decision policy (policy choices, all configurable)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DecisionPolicy:
    """Thresholds of the recommendation rules.

    * ``materiality_risk_reduction``: smallest absolute risk reduction (window-mean
      failure probability) worth acting on. Policy choice, not a cost: an action
      whose estimated benefit is below it is reported as NEGLIGIBLE_BENEFIT.
    * ``reduced_reliability_inflation``: for estimates flagged REDUCED_RELIABILITY
      the distance from the point estimate to each envelope bound is multiplied by
      this factor. Derivation: Phase 3's worst observed coverage of nominal 95%
      intervals was 0.70, i.e. an effective z of 1.04 instead of 1.96, a ratio of
      1.9; rounded up to 2.0. This is a heuristic correction, not a calibrated one.
    """

    materiality_risk_reduction: float = 0.01
    reduced_reliability_inflation: float = 2.0

    def __post_init__(self) -> None:
        if self.materiality_risk_reduction < 0:
            raise ValueError("materiality threshold must be >= 0")
        if self.reduced_reliability_inflation < 1:
            raise ValueError("inflation factor must be >= 1")


#: Tolerance on the sum of operator-supplied scenario probabilities.
PROBABILITY_SUM_TOLERANCE = 1e-6

# ---------------------------------------------------------------------------------------------
# Model-derived alarm references (synthetic failure-risk model parameters, NOT safety limits)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ModelReference:
    variable: str
    reference: float
    direction: str  # "above" = stress when above the reference; "below" = stress when below
    code: str
    parameter: str


_P = DEFAULT_PARAMETERS
MODEL_REFERENCES: tuple[ModelReference, ...] = (
    ModelReference("coolant_pressure", _P.risk_pressure_ref_bar, "above", "MODEL_PRESSURE_REFERENCE_EXCEEDED",
                   "risk_pressure_ref_bar"),
    ModelReference("outlet_temperature", _P.risk_outlet_ref_c, "above", "MODEL_TEMPERATURE_REFERENCE_EXCEEDED",
                   "risk_outlet_ref_c"),
    ModelReference("bearing_temperature", _P.risk_bearing_ref_c, "above", "MODEL_TEMPERATURE_REFERENCE_EXCEEDED",
                   "risk_bearing_ref_c"),
    ModelReference("vibration", _P.risk_vibration_ref, "above", "MODEL_VIBRATION_REFERENCE_EXCEEDED",
                   "risk_vibration_ref"),
    ModelReference("motor_current", _P.risk_current_ref_a, "above", "MODEL_CURRENT_REFERENCE_EXCEEDED",
                   "risk_current_ref_a"),
    ModelReference("effective_coolant_flow", _P.risk_flow_ref_lpm, "below", "MODEL_FLOW_REFERENCE_UNDERSHOT",
                   "risk_flow_ref_lpm"),
)
MODEL_REFERENCE_NOTE = (
    "Reference value of a term in the synthetic failure-risk model; not a regulatory, certified or "
    "manufacturer safety limit."
)


def config_dict(obj: Any) -> dict[str, Any]:
    return asdict(obj)
