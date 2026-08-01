"""Current-checkpoint closeout draft and confirmation routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse

from study_trace.application import closeout as closeout_service
from study_trace.web_api.etag import require_if_match
from study_trace.web_api.schemas import CloseoutConfirmRequest, CloseoutPrepareRequest
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(prefix="/api/v1/closeout", tags=["closeout"])


@router.get("/drafts/{draft_id}", dependencies=[Depends(require_session)])
def recover_draft(draft_id: str) -> JSONResponse:
    recovered = closeout_service.recover_draft(draft_id)
    response = JSONResponse({"draft": recovered["draft"]})
    response.headers["ETag"] = str(recovered["version"])
    return response


@router.delete(
    "/drafts/{draft_id}",
    status_code=204,
    dependencies=[Depends(require_mutation)],
)
def discard_draft(
    draft_id: str,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> Response:
    closeout_service.discard_draft(draft_id, expected_version=if_match)
    return Response(status_code=204)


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
        body.model_dump(exclude_unset=True),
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
