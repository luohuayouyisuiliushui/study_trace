"""Current daily execution-card route."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from study_trace.application import daily as daily_service
from study_trace.web_api.etag import value_etag
from study_trace.web_api.security import require_session


router = APIRouter(
    prefix="/api/v1/daily-plan",
    tags=["daily-plan"],
    dependencies=[Depends(require_session)],
)


@router.get("")
def daily_plan(
    readiness: Literal["low", "normal", "high"] | None = None,
    stop_at: str | None = None,
    track: Literal["required", "enhancement"] = "required",
) -> JSONResponse:
    plan = daily_service.get_daily_plan(
        readiness=readiness,
        stop_at=stop_at,
        track=track,
    )
    response = JSONResponse(plan)
    response.headers["ETag"] = value_etag(plan)
    return response
