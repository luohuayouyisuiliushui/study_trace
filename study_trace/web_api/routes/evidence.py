"""Allowlisted current-checkpoint evidence routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from study_trace.application import closeout as closeout_service
from study_trace.web_api.schemas import EvidenceWriteRequest
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(prefix="/api/v1/evidence", tags=["evidence"])


def _response(payload: dict) -> JSONResponse:
    response = JSONResponse(payload)
    response.headers["ETag"] = str(payload["version"])
    return response


@router.get("", dependencies=[Depends(require_session)])
def read_evidence() -> JSONResponse:
    return _response(closeout_service.read_current_evidence())


@router.put("", dependencies=[Depends(require_mutation)])
def write_evidence(
    body: EvidenceWriteRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    return _response(
        closeout_service.write_current_evidence(
            body.text,
            expected_version=if_match,
        )
    )


@router.get("/verification", dependencies=[Depends(require_session)])
def verify_evidence() -> dict:
    return closeout_service.verify_current_checkpoint()
