"""Request/response models for the Phase 4 optimizer endpoints.

They mirror :mod:`causaltwin.optimization.schemas`; the engine re-validates
everything, so these models only shape and type-check the JSON.
"""

from __future__ import annotations

from typing import Any, Literal

from causaltwin.optimization.config import ACTION_IDS
from causaltwin.simulator.scenarios import ScenarioName
from pydantic import BaseModel, Field, model_validator


class HardLimitModel(BaseModel):
    variable: str = Field(examples=["coolant_pressure"])
    unit: str = Field(description="Must equal the variable's unit in the variable catalogue", examples=["bar"])
    maximum: float | None = None
    minimum: float | None = None
    source: str = Field(description="Who defined the limit (e.g. plant engineering standard)")
    rationale: str
    statistic: Literal["any_episode_peak", "window_mean"] = "any_episode_peak"


class ActionCostModel(BaseModel):
    action_id: str
    direct_cost: float | None = Field(None, ge=0)
    downtime_minutes: float | None = Field(None, ge=0)
    production_loss_units: float | None = Field(None, ge=0)
    operator_defined_burden: float | None = Field(None, ge=0)
    cost_source: str | None = None
    assumptions: str | None = None
    last_updated: str | None = None


class CostProfileModel(BaseModel):
    source: str = Field(description="Origin of the cost data (required)")
    entries: list[ActionCostModel]
    currency: str | None = Field(None, description="Unit of every direct_cost (required if any is given)")
    production_unit: str | None = None
    burden_unit: str | None = None
    weights: dict[str, float] | None = Field(
        None, description="Explicit utility weights: 'risk' (required, > 0) and any of direct_cost, "
                          "downtime_minutes, production_loss_units, operator_defined_burden. No defaults.")


class RecommendRequest(BaseModel):
    mode: Literal["known", "robust", "weighted"]
    scenario: ScenarioName | None = Field(None, description="known mode: the diagnosed scenario")
    scenarios: list[ScenarioName] | None = Field(None, description="robust mode: plausible scenarios")
    probabilities: dict[ScenarioName, float] | None = Field(
        None, description="weighted mode: operator-supplied probabilities (sum to 1)")
    probability_source: str | None = Field(None, description="weighted mode: operator or documented diagnostic")
    hard_limits: list[HardLimitModel] = Field(default_factory=list)
    cost_profile: CostProfileModel | None = None
    excluded_actions: list[str] = Field(default_factory=list, description=f"Subset of {', '.join(ACTION_IDS)}")
    materiality_risk_reduction: float | None = Field(None, ge=0, description="Override of the policy threshold")
    reduced_reliability_inflation: float | None = Field(None, ge=1)

    @model_validator(mode="after")
    def _mode_fields(self) -> RecommendRequest:
        if self.mode == "known" and self.scenario is None:
            raise ValueError("known mode requires 'scenario'")
        if self.mode == "robust" and not self.scenarios:
            raise ValueError("robust mode requires 'scenarios'")
        if self.mode == "weighted" and (not self.probabilities or not self.probability_source):
            raise ValueError("weighted mode requires 'probabilities' and 'probability_source'")
        return self


class RecommendResponse(BaseModel):
    decision: str
    selected_action: str | None
    scenario_mode: str
    scenario: str | None
    scenarios: list[str]
    scenario_probabilities: dict[str, float] | None
    probability_source: str | None
    objective_name: str
    estimated_risk_reduction: float | None
    conservative_lower_bound: float | None
    conservative_upper_bound: float | None
    decision_lower_bound: float | None
    bounds_refer_to_scenario: str | None
    n_episodes: int | None
    uncertainty_reliability: str | None
    cost_optimization_available: bool
    hard_constraints_satisfied: bool
    model_warnings: list[dict[str, Any]]
    all_model_warnings: list[dict[str, Any]] = Field(
        default_factory=list, description="Model-alarm warnings for every evaluated action in the requested scenarios")
    evidence: list[dict[str, Any]]
    alternatives: list[dict[str, Any]] = Field(description="All tested actions in rank order (best first)")
    action_cells: dict[str, list[dict[str, Any]]] = Field(
        default_factory=dict, description="Per-action, per-scenario evidence cells (estimate, envelope, decision "
                                          "bounds, reliability, flags, n, stage, seed, status)")
    no_intervention: dict[str, Any]
    cost: dict[str, Any]
    utility: list[dict[str, Any]] | None
    pareto: dict[str, Any]
    hard_constraints: dict[str, Any]
    policy: dict[str, Any]
    abstention_reason: str
    reasoning_trace: list[str]
    direct_edge_claimed: bool
    search_scope: str
    validity_warning: str
    evidence_package: dict[str, Any]


class ActionTemplateModel(BaseModel):
    action_id: str
    intervention: str
    variable: str
    value: float
    description: str
    semantics: str


class ActionsResponse(BaseModel):
    actions: list[ActionTemplateModel]
    note: str
    evidence_package_available: bool
    evidence_scenarios: list[str]
