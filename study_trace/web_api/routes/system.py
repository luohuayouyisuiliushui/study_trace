"""Service identity and browser-session routes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from study_trace.web_api.schemas import SessionResponse
from study_trace.web_api.security import issue_browser_session


router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/identity")
def identity() -> dict[str, str]:
    return {"application": "study_trace", "apiVersion": "v1"}


@router.get("/session", response_model=SessionResponse)
def browser_session(request: Request, response: Response) -> dict[str, str]:
    return issue_browser_session(request, response)
