"""Adapter for the Phase 4 optimizer endpoints; all decision logic is in ``causaltwin.optimization``.

Requests are answered from a saved, validated optimization package (written by
``scripts/run_optimizer.py``); no simulation runs inside a request.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from causaltwin.estimation.action_catalog import ACTIONS
from causaltwin.optimization import (
    CostProfile,
    DecisionPolicy,
    DecisionRequest,
    EvidenceError,
    HardLimit,
    OptimizationPackage,
    ScenarioSpec,
    load_optimization_package,
    recommend,
)
from causaltwin.optimization.recommendation_engine import policy_from_package
from causaltwin.optimization.serialization import jsonable

from app.core.config import Settings
from app.schemas.optimizer import (
    ActionsResponse,
    ActionTemplateModel,
    RecommendRequest,
    RecommendResponse,
)

ACTIONS_NOTE = ("Finite catalogue of idealised hard interventions in the synthetic model: each replaces one "
                "structural equation by a constant from step 360 to the episode end. A forced coolant command "
                "overrides the controller (it is not a setpoint change); a fixed load is not a free efficiency "
                "gain; cleaning and replacement have no modelled duration or cost.")


class OptimizerUnavailableError(RuntimeError):
    """No valid optimization package is available to answer requests."""


@lru_cache(maxsize=4)
def _package(directory: str) -> OptimizationPackage:
    return load_optimization_package(Path(directory))


def get_package(settings: Settings) -> OptimizationPackage:
    try:
        return _package(str(settings.resolved_optimization_package_dir()))
    except EvidenceError as exc:
        raise OptimizerUnavailableError(str(exc)) from exc


def list_actions(settings: Settings) -> ActionsResponse:
    try:
        scen = list(get_package(settings).scenarios)
        available = True
    except OptimizerUnavailableError:
        scen, available = [], False
    return ActionsResponse(
        actions=[ActionTemplateModel(action_id=a.action_id, intervention=a.notation(360), variable=a.variable,
                                     value=a.value, description=a.description, semantics=a.semantics)
                 for a in ACTIONS],
        note=ACTIONS_NOTE, evidence_package_available=available, evidence_scenarios=scen)


def recommend_action(request: RecommendRequest, settings: Settings) -> RecommendResponse:
    pkg = get_package(settings)
    if request.mode == "known":
        spec = ScenarioSpec.known(request.scenario.value)  # type: ignore[union-attr]
    elif request.mode == "robust":
        spec = ScenarioSpec.robust([s.value for s in request.scenarios or []])
    else:
        spec = ScenarioSpec.weighted({k.value: v for k, v in (request.probabilities or {}).items()},
                                     request.probability_source or "")
    limits = tuple(HardLimit(**lim.model_dump()) for lim in request.hard_limits)
    cost = CostProfile.from_dict(request.cost_profile.model_dump()) if request.cost_profile else None
    base = policy_from_package(pkg)
    policy = DecisionPolicy(
        materiality_risk_reduction=(base.materiality_risk_reduction if request.materiality_risk_reduction is None
                                    else request.materiality_risk_reduction),
        reduced_reliability_inflation=(base.reduced_reliability_inflation
                                       if request.reduced_reliability_inflation is None
                                       else request.reduced_reliability_inflation))
    d = recommend(pkg, DecisionRequest(spec, limits, cost, tuple(request.excluded_actions)), policy)
    d = jsonable(d)
    return RecommendResponse(**{k: d[k] for k in RecommendResponse.model_fields})
