"""HTTP routes. Handlers are thin: validation by Pydantic, computation in the engine.

Handlers are synchronous on purpose: simulations are CPU-bound, and FastAPI runs
sync handlers in a worker thread so the event loop stays responsive.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app import __version__
from app.core.config import Settings, get_settings
from app.schemas.evidence import ActionStudyRequest, ActionStudyResponse
from app.schemas.optimizer import ActionsResponse, RecommendRequest, RecommendResponse
from app.schemas.simulator import (
    CompareRequest,
    CompareResponse,
    GenerateRequest,
    GenerateResponse,
    HealthResponse,
    InterveneRequest,
    InterveneResponse,
    ScenariosResponse,
)
from app.services import evidence_service, optimizer_service, simulator_service

health_router = APIRouter(tags=["health"])
simulator_router = APIRouter(prefix="/api/v1/simulator", tags=["simulator"])
evidence_router = APIRouter(prefix="/api/v1/evidence", tags=["evidence"])
optimizer_router = APIRouter(prefix="/api/v1/optimizer", tags=["optimizer"])


@health_router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service status."""
    return HealthResponse(status="ok", service=settings.app_name, version=__version__)


@simulator_router.get("/scenarios", response_model=ScenariosResponse, summary="List scenarios and variables")
def scenarios() -> ScenariosResponse:
    """Operating scenarios, their exogenous context distributions and the variable catalogue."""
    return simulator_service.list_scenarios()


@simulator_router.post("/generate", response_model=GenerateResponse, summary="Generate synthetic telemetry")
def generate(request: GenerateRequest, settings: Settings = Depends(get_settings)) -> GenerateResponse:
    """Simulate episodes of the requested scenarios (deterministic for a given seed)."""
    return simulator_service.generate(request, settings)


@simulator_router.post(
    "/intervene", response_model=InterveneResponse, summary="Paired do()-intervention experiment"
)
def intervene(request: InterveneRequest, settings: Settings = Depends(get_settings)) -> InterveneResponse:
    """Simulate the same episodes with and without hard interventions and report the effect."""
    return simulator_service.intervene(request, settings)


@simulator_router.post("/compare", response_model=CompareResponse, summary="Rank candidate interventions")
def compare(request: CompareRequest, settings: Settings = Depends(get_settings)) -> CompareResponse:
    """Evaluate candidate interventions on shared paired episodes and rank by risk reduction."""
    return simulator_service.compare(request, settings)


@evidence_router.post(
    "/action-study", response_model=ActionStudyResponse, summary="Sustained action vs paired baseline"
)
def action_study(request: ActionStudyRequest, settings: Settings = Depends(get_settings)) -> ActionStudyResponse:
    """Run one synthetic action template from step 360 against its own paired baseline episodes."""
    return evidence_service.action_study(request, settings)


@optimizer_router.get("/actions", response_model=ActionsResponse, summary="Candidate action templates")
def optimizer_actions(settings: Settings = Depends(get_settings)) -> ActionsResponse:
    """The finite action catalogue the optimizer chooses from, and whether an evidence package is loaded."""
    return optimizer_service.list_actions(settings)


@optimizer_router.post("/recommend", response_model=RecommendResponse, summary="Scenario-aware recommendation")
def optimizer_recommend(request: RecommendRequest, settings: Settings = Depends(get_settings)) -> RecommendResponse:
    """Decide among the action templates and no intervention from the saved evidence package."""
    return optimizer_service.recommend_action(request, settings)
