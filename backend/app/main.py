"""FastAPI application factory for the CausalTwin service."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.routes import evidence_router, health_router, simulator_router
from app.core.config import get_settings
from app.services.simulator_service import RequestTooLargeError
from causaltwin.data.validation import DataValidationError
from causaltwin.simulator.do_operator import InterventionError
from causaltwin.utils.logging import configure_logging

logger = logging.getLogger("causaltwin.api")

DESCRIPTION = """
Causal digital twin of an industrial compressor cooling loop.

Phase 1 exposes the structural causal model: synthetic telemetry generation for five
operating scenarios and paired `do()`-intervention experiments in which structural
equations are replaced, not risk scores edited. All effects are properties of the
synthetic model.

Phase 3 adds `/api/v1/evidence/action-study`: a sustained synthetic action compared with its own
paired baseline, with paired t and episode-bootstrap intervals (Monte Carlo variation only).
"""


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    app = FastAPI(title=settings.app_name, version=__version__, description=DESCRIPTION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.exception_handler(InterventionError)
    async def _intervention_error(_: Request, exc: InterventionError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc), "type": "invalid_intervention"})

    @app.exception_handler(RequestTooLargeError)
    async def _too_large(_: Request, exc: RequestTooLargeError) -> JSONResponse:
        return JSONResponse(status_code=413, content={"detail": str(exc), "type": "request_too_large"})

    @app.exception_handler(DataValidationError)
    async def _data_error(_: Request, exc: DataValidationError) -> JSONResponse:
        logger.error("generated data failed validation", extra={"error": str(exc)})
        return JSONResponse(status_code=500, content={"detail": str(exc), "type": "data_validation_failed"})

    @app.exception_handler(KeyError)
    async def _key_error(_: Request, exc: KeyError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc.args[0]) if exc.args else str(exc),
                                                      "type": "invalid_request"})

    @app.exception_handler(ValueError)
    async def _value_error(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc), "type": "invalid_request"})

    app.include_router(health_router)
    app.include_router(simulator_router)
    app.include_router(evidence_router)
    logger.info("app created", extra={"environment": settings.environment})
    return app


app = create_app()
