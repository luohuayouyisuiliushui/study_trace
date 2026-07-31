"""Stable, sanitized HTTP error responses."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from study_trace.web_api.etag import StateConflict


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
