"""Request/response models of the simulator API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from causaltwin.simulator.scenarios import ScenarioName

TelemetryView = Literal["observed", "latent"]


class HealthResponse(BaseModel):
    """Liveness information."""

    status: Literal["ok"]
    service: str
    version: str


class ScenarioInfo(BaseModel):
    """Description of one operating scenario and its sampling distribution."""

    name: ScenarioName
    description: str
    context_distribution: dict[str, Any]


class VariableInfo(BaseModel):
    """Catalogue entry of one variable."""

    name: str
    unit: str
    description: str
    role: str
    subsystem: str
    valid_min: float
    valid_max: float
    intervenable: bool
    actionable: bool


class ScenariosResponse(BaseModel):
    """Scenario list plus the variable catalogue."""

    scenarios: list[ScenarioInfo]
    variables: list[VariableInfo]
    timestep_minutes: float
    risk_horizon_minutes: float


class GenerateRequest(BaseModel):
    """Generate synthetic telemetry."""

    model_config = ConfigDict(json_schema_extra={"example": {
        "scenarios": ["NORMAL_OPERATION", "COOLING_BLOCKAGE"], "n_episodes_per_scenario": 2,
        "n_steps": 240, "seed": 7, "view": "observed", "include_telemetry": False,
    }})

    scenarios: list[ScenarioName] = Field(default_factory=lambda: list(ScenarioName), min_length=1)
    n_episodes_per_scenario: int = Field(default=1, ge=1)
    n_steps: int = Field(default=720, ge=2)
    seed: int = Field(default=0, ge=0)
    view: TelemetryView = "observed"
    include_telemetry: bool = True


class ScenarioRiskStats(BaseModel):
    """Per-scenario summary of a generated dataset."""

    scenario: str
    n_episodes: int
    mean_risk: float
    median_risk: float
    p95_risk: float
    max_risk: float
    events_per_episode: float


class GenerateResponse(BaseModel):
    """Generated dataset summary and (optionally) its rows."""

    n_rows: int
    n_episodes: int
    columns: list[str]
    seed: int
    view: TelemetryView
    scenario_summary: list[ScenarioRiskStats]
    telemetry: list[dict[str, Any]] | None = None


class InterventionModel(BaseModel):
    """A hard intervention do(variable = value) on recorded steps [start_step, end_step)."""

    variable: str = Field(examples=["coolant_command"])
    value: float = Field(examples=[0.9])
    start_step: int = Field(default=0, ge=0)
    end_step: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _window(self) -> InterventionModel:
        if self.end_step is not None and self.end_step <= self.start_step:
            raise ValueError("end_step must be greater than start_step")
        return self


class InterveneRequest(BaseModel):
    """Paired baseline-versus-intervention simulation."""

    model_config = ConfigDict(json_schema_extra={"example": {
        "scenario": "COOLING_BLOCKAGE",
        "interventions": [{"variable": "blockage_index", "value": 0.03, "start_step": 360}],
        "n_episodes": 10, "n_steps": 720, "seed": 0, "include_telemetry": False,
    }})

    scenario: ScenarioName
    interventions: list[InterventionModel] = Field(min_length=1)
    n_episodes: int = Field(default=1, ge=1)
    n_steps: int = Field(default=720, ge=2)
    seed: int = Field(default=0, ge=0)
    evaluation_start: int | None = Field(default=None, ge=0)
    evaluation_end: int | None = Field(default=None, ge=1)
    include_telemetry: bool = False
    telemetry_view: TelemetryView = "latent"


class EffectModel(BaseModel):
    """Paired Monte Carlo estimate of failure-risk reduction (simulator uncertainty only)."""

    baseline_risk: float
    intervened_risk: float
    absolute_risk_reduction: float
    relative_risk_reduction: float | None
    std_error: float | None
    ci95_low: float | None
    ci95_high: float | None
    n_episodes: int


class VariableChangeModel(BaseModel):
    """Change of one variable over the evaluation window."""

    variable: str
    baseline_mean: float
    intervened_mean: float
    mean_difference: float
    max_abs_difference: float
    is_ground_truth_descendant: bool
    changed: bool


class AppliedIntervention(InterventionModel):
    """Intervention echoed back with its do() notation."""

    notation: str


class InterveneResponse(BaseModel):
    """Result of a paired intervention experiment."""

    scenario: str
    seed: int
    n_episodes: int
    interventions: list[AppliedIntervention]
    evaluation_window: tuple[int, int]
    window_mean_risk: EffectModel
    final_step_risk: EffectModel
    downstream_changes: list[VariableChangeModel]
    per_episode: list[dict[str, Any]]
    baseline_telemetry: list[dict[str, Any]] | None = None
    intervened_telemetry: list[dict[str, Any]] | None = None
    validity_note: str


class CandidateModel(BaseModel):
    """A labelled candidate (joint) intervention."""

    label: str = Field(min_length=1, max_length=80)
    interventions: list[InterventionModel] = Field(min_length=1)


class CompareRequest(BaseModel):
    """Rank several candidate interventions against one paired baseline."""

    model_config = ConfigDict(json_schema_extra={"example": {
        "scenario": "OVERLOAD_CONDITION",
        "candidates": [
            {"label": "reduce load", "interventions": [{"variable": "operating_load", "value": 0.65, "start_step": 360}]},
            {"label": "max cooling", "interventions": [{"variable": "coolant_command", "value": 0.9, "start_step": 360}]},
        ],
        "n_episodes": 20, "n_steps": 720, "seed": 0,
    }})

    scenario: ScenarioName
    candidates: list[CandidateModel] = Field(min_length=1, max_length=20)
    n_episodes: int = Field(default=20, ge=1)
    n_steps: int = Field(default=720, ge=2)
    seed: int = Field(default=0, ge=0)
    evaluation_start: int | None = Field(default=None, ge=0)
    evaluation_end: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _unique_labels(self) -> CompareRequest:
        labels = [c.label for c in self.candidates]
        if len(set(labels)) != len(labels):
            raise ValueError("candidate labels must be unique")
        return self


class RankedCandidate(BaseModel):
    """One row of the intervention ranking."""

    rank: int
    label: str
    interventions: list[AppliedIntervention]
    window_mean_risk: EffectModel
    final_step_risk: EffectModel


class CompareResponse(BaseModel):
    """Candidates ranked by absolute reduction in window-mean failure risk."""

    scenario: str
    seed: int
    n_episodes: int
    evaluation_window: tuple[int, int]
    baseline_mean_risk: float
    ranking: list[RankedCandidate]
    validity_note: str
