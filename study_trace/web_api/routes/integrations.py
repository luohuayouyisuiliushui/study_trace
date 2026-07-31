"""External integration availability without exposing credentials."""

from fastapi import APIRouter, Depends, Request

from study_trace.application import integrations as service
from study_trace.web_api import diagnostics
from study_trace.web_api.security import require_session


router = APIRouter(
    prefix="/api/v1/integrations",
    tags=["integrations"],
    dependencies=[Depends(require_session)],
)


@router.get("/health")
def health(request: Request):
    return service.health(recent_service_errors=diagnostics.recent(request.app))
