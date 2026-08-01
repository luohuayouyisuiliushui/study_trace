"""Authenticated ordinary-record, export, and audit-event routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from study_trace.application import records as service
from study_trace.audit_events import AuditEventError
from study_trace.web_api.etag import require_if_match, value_etag
from study_trace.web_api.errors import ApiError
from study_trace.web_api.schemas import (
    CorrectionRequest,
    GuidedCheckinPreviewRequest,
    GuidedCheckinSaveRequest,
    OrdinaryRecordRequest,
    RevocationRequest,
)
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(prefix="/api/v1/records", tags=["records"])


def _version() -> str:
    return value_etag(service.raw_records())


@router.get("", dependencies=[Depends(require_session)])
def list_records() -> JSONResponse:
    response = JSONResponse(service.history())
    response.headers["ETag"] = _version()
    return response


def _save(
    values: OrdinaryRecordRequest,
    action: str,
    if_match: str | None,
) -> JSONResponse:
    require_if_match(if_match, _version())
    if values.confirmed is not True:
        raise ApiError(
            code="record_confirmation_required",
            message="保存记录前需要明确确认",
            status_code=422,
        )
    fields = values.model_dump(
        exclude={"confirmed", "record_date"},
        exclude_unset=True,
    )
    record = service.create_ordinary_record(
        fields,
        record_date=values.record_date,
        expected_version=if_match,
    )
    response = JSONResponse({"record": record}, status_code=201)
    response.headers["ETag"] = _version()
    return response


@router.post("/log", status_code=201, dependencies=[Depends(require_mutation)])
def log(
    body: OrdinaryRecordRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    return _save(body, "log", if_match)


@router.post("/checkin/preview", dependencies=[Depends(require_mutation)])
def checkin_preview(body: GuidedCheckinPreviewRequest):
    try:
        return service.preview_checkin(body.answers)
    except ValueError as error:
        raise ApiError(
            code="checkin_answer_invalid",
            message=str(error),
            status_code=422,
        ) from error


@router.post("/checkin", status_code=201, dependencies=[Depends(require_mutation)])
def checkin(
    body: GuidedCheckinSaveRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    require_if_match(if_match, _version())
    if body.confirmed is not True:
        raise ApiError(
            code="checkin_confirmation_required",
            message="保存引导式记录前需要明确确认",
            status_code=422,
        )
    try:
        record = service.create_checkin(
            body.answers,
            confirmed=True,
            expected_version=if_match,
        )
    except ValueError as error:
        raise ApiError(
            code="checkin_invalid",
            message=str(error),
            status_code=422,
        ) from error
    response = JSONResponse({"record": record}, status_code=201)
    response.headers["ETag"] = _version()
    return response


@router.get("/{record_id}/revocation-preview", dependencies=[Depends(require_session)])
def preview_revocation(record_id: str):
    try:
        return service.revocation_preview(record_id)
    except (ValueError, AuditEventError) as error:
        raise ApiError(
            code="revocation_preview_invalid",
            message=str(error),
            status_code=422,
        ) from error


@router.post("/export", dependencies=[Depends(require_mutation)])
def export() -> JSONResponse:
    _text, path = service.export_csv()
    return JSONResponse({"download": path.name})


@router.post("/{record_id}/corrections", dependencies=[Depends(require_mutation)])
def correct(
    record_id: str,
    body: CorrectionRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    require_if_match(if_match, _version())
    if body.confirmed is not True:
        raise ApiError(
            code="correction_confirmation_required",
            message="追加更正前需要明确确认",
            status_code=422,
        )
    try:
        event = service.append_correction(
            record_id,
            body.changes,
            body.reason,
            expected_version=if_match,
        )
    except AuditEventError as error:
        raise ApiError(
            code="audit_invalid",
            message=str(error),
            status_code=422,
        ) from error
    response = JSONResponse({"event": event}, status_code=201)
    response.headers["ETag"] = _version()
    return response


@router.post("/{record_id}/revocations", dependencies=[Depends(require_mutation)])
def revoke(
    record_id: str,
    body: RevocationRequest,
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> JSONResponse:
    require_if_match(if_match, _version())
    target = next((item for item in service.list_records() if item.get("record_id") == record_id), None)
    if target is None or body.checkpoint_confirmation != target.get("checkpoint_id"):
        raise ApiError(code="revocation_confirmation_invalid", message="撤销需要输入匹配的检查点 ID", status_code=422)
    try:
        event = service.append_revocation(
            record_id,
            body.reason,
            expected_version=if_match,
        )
    except AuditEventError as error:
        raise ApiError(
            code="revocation_invalid",
            message=str(error),
            status_code=409 if "已经撤销" in str(error) else 422,
        ) from error
    response = JSONResponse({"event": event}, status_code=201)
    response.headers["ETag"] = _version()
    return response
