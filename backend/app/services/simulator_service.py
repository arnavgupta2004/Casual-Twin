"""Adapter between the HTTP schemas and the scientific engine.

All computation happens in ``causaltwin``; this module only translates
request models into engine calls, enforces size limits and shapes responses.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import Settings
from app.schemas.simulator import (
    AppliedIntervention,
    CompareRequest,
    CompareResponse,
    EffectModel,
    GenerateRequest,
    GenerateResponse,
    InterveneRequest,
    InterveneResponse,
    InterventionModel,
    RankedCandidate,
    ScenarioInfo,
    ScenarioRiskStats,
    ScenariosResponse,
    VariableChangeModel,
    VariableInfo,
)
from causaltwin.data.generator import generate_episodes
from causaltwin.simulator.do_operator import Intervention
from causaltwin.simulator.interventions import EffectEstimate, compare_interventions, simulate_intervention
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS
from causaltwin.simulator.scenarios import SCENARIOS
from causaltwin.simulator.variables import VARIABLES

VALIDITY_NOTE = (
    "Effects are exact interventional quantities of the synthetic structural causal model "
    "(paired simulations with shared exogenous noise). Confidence intervals reflect Monte Carlo "
    "variation across simulated episodes only. They are not evidence about a real plant."
)


class RequestTooLargeError(ValueError):
    """Raised when a request exceeds the configured simulation budget."""


def _check_budget(settings: Settings, n_episodes: int, n_steps: int, telemetry_rows: int | None = None) -> None:
    if n_episodes > settings.max_episodes:
        raise RequestTooLargeError(f"n_episodes={n_episodes} exceeds the limit of {settings.max_episodes}")
    if n_steps > settings.max_steps:
        raise RequestTooLargeError(f"n_steps={n_steps} exceeds the limit of {settings.max_steps}")
    if telemetry_rows is not None and telemetry_rows > settings.max_telemetry_rows:
        raise RequestTooLargeError(
            f"returning {telemetry_rows} telemetry rows exceeds the limit of {settings.max_telemetry_rows}; "
            "set include_telemetry=false or reduce n_episodes/n_steps"
        )


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    return frame.replace({np.nan: None}).to_dict(orient="records")


def _to_engine(items: list[InterventionModel]) -> tuple[Intervention, ...]:
    return tuple(Intervention(i.variable, i.value, i.start_step, i.end_step) for i in items)


def _applied(interventions: tuple[Intervention, ...]) -> list[AppliedIntervention]:
    return [
        AppliedIntervention(
            variable=iv.variable, value=iv.value, start_step=iv.start_step,
            end_step=iv.end_step, notation=iv.describe(),
        )
        for iv in interventions
    ]


def _effect(effect: EffectEstimate) -> EffectModel:
    return EffectModel(**asdict(effect))


def list_scenarios() -> ScenariosResponse:
    """Scenarios, their context distributions and the variable catalogue."""
    scenarios = []
    for spec in SCENARIOS.values():
        distribution = {k: v for k, v in asdict(spec).items() if k not in ("name", "description")}
        scenarios.append(ScenarioInfo(name=spec.name, description=spec.description, context_distribution=distribution))
    variables = [
        VariableInfo(
            name=v.name, unit=v.unit, description=v.description, role=v.role.value, subsystem=v.subsystem,
            valid_min=v.valid_min, valid_max=v.valid_max, intervenable=v.intervenable, actionable=v.actionable,
        )
        for v in VARIABLES
    ]
    p = DEFAULT_PARAMETERS
    return ScenariosResponse(
        scenarios=scenarios,
        variables=variables,
        timestep_minutes=p.dt_minutes,
        risk_horizon_minutes=p.risk_horizon_steps * p.dt_minutes,
    )


def generate(request: GenerateRequest, settings: Settings) -> GenerateResponse:
    """Generate telemetry for the requested scenarios."""
    n_rows = len(request.scenarios) * request.n_episodes_per_scenario * request.n_steps
    _check_budget(
        settings, len(request.scenarios) * request.n_episodes_per_scenario, request.n_steps,
        n_rows if request.include_telemetry else None,
    )
    frame = generate_episodes(
        request.scenarios, request.n_episodes_per_scenario, request.seed, request.n_steps, view=request.view
    )
    stats = []
    for scenario, group in frame.groupby("scenario", sort=False):
        risk = group["failure_risk"]
        stats.append(
            ScenarioRiskStats(
                scenario=str(scenario),
                n_episodes=int(group["episode_id"].nunique()),
                mean_risk=float(risk.mean()),
                median_risk=float(risk.median()),
                p95_risk=float(risk.quantile(0.95)),
                max_risk=float(risk.max()),
                events_per_episode=float(group.groupby("episode_id")["failure_event"].sum().mean()),
            )
        )
    return GenerateResponse(
        n_rows=len(frame),
        n_episodes=int(frame["episode_id"].nunique()),
        columns=list(frame.columns),
        seed=request.seed,
        view=request.view,
        scenario_summary=stats,
        telemetry=_records(frame) if request.include_telemetry else None,
    )


def intervene(request: InterveneRequest, settings: Settings) -> InterveneResponse:
    """Run a paired baseline/intervention experiment."""
    rows = request.n_episodes * request.n_steps
    _check_budget(settings, request.n_episodes, request.n_steps, rows if request.include_telemetry else None)
    comparison = simulate_intervention(
        request.scenario,
        _to_engine(request.interventions),
        n_episodes=request.n_episodes,
        seed=request.seed,
        n_steps=request.n_steps,
        evaluation_start=request.evaluation_start,
        evaluation_end=request.evaluation_end,
    )
    include = request.include_telemetry
    return InterveneResponse(
        scenario=comparison.scenario,
        seed=comparison.seed,
        n_episodes=request.n_episodes,
        interventions=_applied(comparison.interventions),
        evaluation_window=(comparison.evaluation_start, comparison.evaluation_end),
        window_mean_risk=_effect(comparison.effect),
        final_step_risk=_effect(comparison.final_step_effect),
        downstream_changes=[VariableChangeModel(**asdict(c)) for c in comparison.downstream_changes],
        per_episode=_records(comparison.per_episode),
        baseline_telemetry=_records(comparison.baseline_frame(request.telemetry_view)) if include else None,
        intervened_telemetry=_records(comparison.intervened_frame(request.telemetry_view)) if include else None,
        validity_note=VALIDITY_NOTE,
    )


def compare(request: CompareRequest, settings: Settings) -> CompareResponse:
    """Rank candidate interventions on shared paired episodes."""
    _check_budget(settings, request.n_episodes * (len(request.candidates) + 1), request.n_steps)
    ranking = compare_interventions(
        request.scenario,
        {c.label: _to_engine(c.interventions) for c in request.candidates},
        n_episodes=request.n_episodes,
        seed=request.seed,
        n_steps=request.n_steps,
        evaluation_start=request.evaluation_start,
        evaluation_end=request.evaluation_end,
    )
    ranked = [
        RankedCandidate(
            rank=i,
            label=c.label,
            interventions=_applied(c.comparison.interventions),
            window_mean_risk=_effect(c.comparison.effect),
            final_step_risk=_effect(c.comparison.final_step_effect),
        )
        for i, c in enumerate(ranking.candidates, start=1)
    ]
    return CompareResponse(
        scenario=ranking.scenario,
        seed=ranking.seed,
        n_episodes=ranking.n_episodes,
        evaluation_window=(ranking.evaluation_start, ranking.evaluation_end),
        baseline_mean_risk=ranked[0].window_mean_risk.baseline_risk,
        ranking=ranked,
        validity_note=VALIDITY_NOTE,
    )
