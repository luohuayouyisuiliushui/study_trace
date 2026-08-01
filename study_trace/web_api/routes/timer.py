"""Persistent current-checkpoint timer routes."""

from __future__ import annotations

from typing import Annotated, Callable

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from study_trace import session_timer
from study_trace.application import daily as daily_service
from study_trace.application import timer as timer_service
from study_trace.web_api.etag import require_if_match, resource_etag, value_etag
from study_trace.web_api.schemas import TimerStartRequest
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(prefix="/api/v1/timer", tags=["timer"])


def _timer_etag() -> str:
    return resource_etag(session_timer.state_path())


def _timer_response(payload: dict) -> JSONResponse:
    response = JSONResponse(payload)
    response.headers["ETag"] = _timer_etag()
    return response


@router.get("", dependencies=[Depends(require_session)])
def timer_status() -> JSONResponse:
    return _timer_response(timer_service.get_timer_status())


@router.post("/start", dependencies=[Depends(require_mutation)])
def start_timer(
    body: TimerStartRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    current_plan = daily_service.get_daily_plan(stop_at=body.stop_at)
    require_if_match(if_match, value_etag(current_plan))
    cards = current_plan.get("cards") or []
    expected_action = cards[0].get("action_id") if cards else None
    return _timer_response(
        timer_service.start_current_timer(
            stop_at=body.stop_at,
            expected_action=expected_action,
        )
    )


def _transition(
    action: Callable[[], dict],
    if_match: str | None,
) -> JSONResponse:
    require_if_match(if_match, _timer_etag())
    return _timer_response(action())


@router.post("/pause", dependencies=[Depends(require_mutation)])
def pause_timer(
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    return _transition(timer_service.pause_timer, if_match)


@router.post("/resume", dependencies=[Depends(require_mutation)])
def resume_timer(
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    return _transition(timer_service.resume_timer, if_match)


@router.post("/stop", dependencies=[Depends(require_mutation)])
def stop_timer(
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    return _transition(timer_service.stop_timer, if_match)
