"""FastAPI application composition."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse

from study_trace.web_api.config import WebSettings
from study_trace.web_api import diagnostics
from study_trace.web_api.errors import register_error_handlers
from study_trace.web_api.routes import analysis, closeout, daily, evidence, exports, integrations, local_actions, maintenance, plan, records, reviews, system, timer
from study_trace.web_api.security import install_security


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MISSING_BUILD_MESSAGE = (
    "study_trace Web build is missing. Run windows-setup.cmd or "
    "npm run build --prefix web, then start the service again."
)


def _web_dist() -> Path:
    return Path(
        os.environ.get("STUDY_TRACE_WEB_DIST", PROJECT_ROOT / "web" / "dist")
    ).resolve()


def _install_frontend(app: FastAPI) -> None:
    @app.get("/{requested_path:path}", include_in_schema=False)
    def frontend(requested_path: str):
        if requested_path == "api" or requested_path.startswith("api/"):
            raise HTTPException(status_code=404)
        if requested_path in {"docs", "redoc", "openapi.json"}:
            raise HTTPException(status_code=404)
        dist = _web_dist()
        index = dist / "index.html"
        if not index.is_file():
            return PlainTextResponse(MISSING_BUILD_MESSAGE, status_code=503)
        candidate = (dist / requested_path).resolve()
        try:
            candidate.relative_to(dist)
        except ValueError:
            raise HTTPException(status_code=404) from None
        if requested_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index, media_type="text/html")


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
    app.include_router(local_actions.router)
    _install_frontend(app)
    return app
