"""Stable, sanitized HTTP error responses."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from study_trace import ai_checkin, session_timer
from study_trace.application.local_actions import LocalActionError
from study_trace.daily_plan import DailyPlanError
from study_trace.web_api import diagnostics
from study_trace.web_api.etag import StateConflict
from study_trace.workspace import WorkspaceError


class ApiError(RuntimeError):
    def __init__(
        self,
        *,
        code: str,
        message: str,
        status_code: int,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def _request_id(request: Request) -> str:
    current = getattr(request.state, "request_id", None)
    if current:
        return str(current)
    current = secrets.token_hex(16)
    request.state.request_id = current
    return current


def api_error_response(request: Request, error: ApiError) -> JSONResponse:
    request_id = _request_id(request)
    diagnostics.record(
        request.app,
        request_id=request_id,
        code=error.code,
        status=error.status_code,
    )
    response = JSONResponse(
        status_code=error.status_code,
        content={
            "error": {
                "code": error.code,
                "message": error.message,
                "details": error.details,
                "requestId": request_id,
            }
        },
    )
    response.headers["X-Request-ID"] = request_id
    return response


def register_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def assign_request_id(request: Request, call_next):
        request.state.request_id = secrets.token_hex(16)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError):
        return api_error_response(request, error)

    @app.exception_handler(StateConflict)
    async def handle_state_conflict(request: Request, error: StateConflict):
        return api_error_response(
            request,
            ApiError(
                code="state_conflict",
                message=str(error),
                status_code=409,
                details={"currentEtag": error.current_etag},
            ),
        )

    @app.exception_handler(DailyPlanError)
    async def handle_daily_plan_error(request: Request, error: DailyPlanError):
        return api_error_response(
            request,
            ApiError(
                code="daily_plan_invalid",
                message=str(error),
                status_code=422,
            ),
        )

    @app.exception_handler(session_timer.TimerError)
    async def handle_timer_error(request: Request, error: session_timer.TimerError):
        return api_error_response(
            request,
            ApiError(
                code="timer_transition_invalid",
                message=str(error),
                status_code=409,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(request: Request, error: RequestValidationError):
        issues = [
            {
                "location": ".".join(str(part) for part in issue.get("loc", ())),
                "message": str(issue.get("msg") or "请求字段无效"),
                "type": str(issue.get("type") or "validation_error"),
            }
            for issue in error.errors()
        ]
        return api_error_response(
            request,
            ApiError(
                code="request_validation_failed",
                message="请求字段校验失败",
                status_code=422,
                details={"issues": issues},
            ),
        )

    @app.exception_handler(ai_checkin.CheckinError)
    async def handle_closeout_error(request: Request, error: ai_checkin.CheckinError):
        return api_error_response(
            request,
            ApiError(
                code="closeout_invalid",
                message=str(error),
                status_code=422,
            ),
        )

    @app.exception_handler(WorkspaceError)
    async def handle_workspace_error(request: Request, error: WorkspaceError):
        return api_error_response(
            request,
            ApiError(
                code="evidence_scope_invalid",
                message=str(error),
                status_code=422,
            ),
        )

    @app.exception_handler(LocalActionError)
    async def handle_local_action_error(request: Request, error: LocalActionError):
        return api_error_response(
            request,
            ApiError(
                code="local_action_unavailable" if error.unavailable else "local_action_denied",
                message=str(error),
                status_code=503 if error.unavailable else 422,
            ),
        )
