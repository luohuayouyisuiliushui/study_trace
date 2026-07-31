"""Review queue and confirmed review persistence."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from study_trace.application import records as service
from study_trace.web_api.etag import require_if_match, value_etag
from study_trace.web_api.schemas import ReviewSaveRequest
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(prefix="/api/v1/reviews", tags=["reviews"])


def _version():
    return value_etag(service.raw_records())


@router.get("", dependencies=[Depends(require_session)])
def list_reviews():
    return {"reviews": service.due_reviews()}


@router.post("", status_code=201, dependencies=[Depends(require_mutation)])
def save_review(
    body: ReviewSaveRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
):
    require_if_match(if_match, _version())
    record = service.save_review(
        body.model_dump(),
        expected_version=if_match,
    )
    response = JSONResponse({"record": record}, status_code=201)
    response.headers["ETag"] = _version()
    return response
