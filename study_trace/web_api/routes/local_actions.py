"""Allowlisted current-card local entry actions."""

from fastapi import APIRouter, Depends

from study_trace.application import local_actions as service
from study_trace.web_api.security import require_mutation


router = APIRouter(
    prefix="/api/v1/local-actions",
    tags=["local-actions"],
    dependencies=[Depends(require_mutation)],
)


@router.post("/theory/{topic_id}")
def open_theory(topic_id: str) -> dict:
    return service.open_theory(topic_id)


@router.post("/workspace")
def open_workspace() -> dict:
    return service.open_workspace()


@router.post("/joplin")
def open_joplin() -> dict:
    return service.open_joplin()
