"""Request/response models for the Phase 3 evidence endpoints."""

from __future__ import annotations

from causaltwin.estimation.action_catalog import ACTION_INDEX
from causaltwin.simulator.scenarios import ScenarioName
from pydantic import BaseModel, Field


class ActionStudyRequest(BaseModel):
    scenario: ScenarioName = Field(description="Operating scenario")
    action_id: str = Field(description=f"One of: {', '.join(ACTION_INDEX)}", examples=["CLEAN_EXCHANGER"])
    n_episodes: int = Field(30, ge=2, description="Paired episodes (Monte Carlo sample size)")
    seed: int = Field(3030, ge=0)
    bootstrap_replicates: int = Field(1000, ge=100, le=5000)


class ActionStudyResponse(BaseModel):
    scenario: str
    scenario_description: str
    action_id: str
    intervention: str = Field(description="do() notation of the sustained intervention")
    intervention_description: str
    intervention_semantics: str
    evaluation_window: list[int]
    n_episodes: int
    seed: int
    baseline_risk: float = Field(description="Mean failure_risk over the window without the action")
    intervened_risk: float
    absolute_risk_reduction: float = Field(description="baseline_risk - intervened_risk (positive = helps)")
    relative_risk_reduction: float | None
    ci95_low: float | None = Field(description="Paired Student-t interval of the absolute risk reduction")
    ci95_high: float | None
    bootstrap_ci95_low: float
    bootstrap_ci95_high: float
    effect_direction: str
    effect_type: str = Field(description="Total effect of the sustained intervention, not a direct coefficient")
    uncertainty_note: str
    validity_warning: str
