"""Maintenance validation and explicitly confirmed migration."""

from fastapi import APIRouter, Depends

from study_trace.application import maintenance as service
from study_trace.web_api.errors import ApiError
from study_trace.web_api.schemas import MigrationRequest
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(prefix="/api/v1/maintenance", tags=["maintenance"])


@router.get("/validate", dependencies=[Depends(require_session)])
def validate():
    return service.validate()


@router.get("/migration/preflight", dependencies=[Depends(require_session)])
def preflight():
    return service.migration_preflight()


@router.post("/migration", dependencies=[Depends(require_mutation)])
def migrate(body: MigrationRequest):
    try:
        return service.migrate_legacy(body.confirmation)
    except ValueError as error:
        raise ApiError(
            code="migration_confirmation_invalid",
            message=str(error),
            status_code=422,
        ) from error
    except RuntimeError as error:
        raise ApiError(
            code="migration_blocked",
            message=str(error),
            status_code=409,
        ) from error
