"""FastAPI application composition."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from study_trace.web_api.config import WebSettings
from study_trace.web_api import diagnostics
from study_trace.web_api.errors import register_error_handlers
from study_trace.web_api.routes import analysis, closeout, daily, evidence, exports, integrations, maintenance, plan, records, reviews, system, timer
from study_trace.web_api.security import install_security


def create_app(settings: WebSettings | None = None) -> FastAPI:
    resolved = settings or WebSettings.from_env()
    development = resolved.environment == "development"
    app = FastAPI(
        title="study_trace API",
        docs_url="/docs" if development else None,
        redoc_url=None,
        openapi_url="/openapi.json" if development else None,
    )
    diagnostics.initialize(app)
    register_error_handlers(app)
    install_security(app, resolved)
    if development:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(resolved.allowed_origins),
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Content-Type", "If-Match", "X-CSRF-Token"],
        )
    app.include_router(system.router)
    app.include_router(daily.router)
    app.include_router(timer.router)
    app.include_router(evidence.router)
    app.include_router(closeout.router)
    app.include_router(exports.router)
    app.include_router(records.router)
    app.include_router(analysis.router)
    app.include_router(plan.router)
    app.include_router(reviews.router)
    app.include_router(maintenance.router)
    app.include_router(integrations.router)
    return app
