"""Current-checkpoint closeout draft and confirmation routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from study_trace.application import closeout as closeout_service
from study_trace.web_api.etag import require_if_match
from study_trace.web_api.schemas import CloseoutConfirmRequest, CloseoutPrepareRequest
from study_trace.web_api.security import require_mutation


router = APIRouter(prefix="/api/v1/closeout", tags=["closeout"])


@router.post("/drafts", status_code=201, dependencies=[Depends(require_mutation)])
def prepare_draft(
    body: CloseoutPrepareRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    require_if_match(if_match, closeout_service.current_plan_version())
    prepared = closeout_service.prepare_current_closeout(use_ai=body.use_ai)
    response = JSONResponse({"draft": prepared["draft"]}, status_code=201)
    response.headers["ETag"] = str(prepared["version"])
    return response


@router.post(
    "/drafts/{draft_id}/confirm",
    dependencies=[Depends(require_mutation)],
)
def confirm_draft(
    draft_id: str,
    body: CloseoutConfirmRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    result = closeout_service.confirm_current_closeout(
        draft_id,
        body.model_dump(),
        expected_version=if_match,
    )
    response = JSONResponse(
        {
            "record": result["record"],
            "draft": result["draft"],
            "joplin": result["joplin"],
        }
    )
    response.headers["ETag"] = str(result["version"])
    return response
