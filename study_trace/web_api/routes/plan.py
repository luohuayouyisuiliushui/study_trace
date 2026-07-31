"""Plan read models and Web-scoped export."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from study_trace.application import analysis as service
from study_trace.web_api.errors import ApiError
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(
    prefix="/api/v1/plan",
    tags=["plan"],
    dependencies=[Depends(require_session)],
)


@router.get("")
def plan():
    return service.plan()


@router.get("/check")
def check(request: Request):
    if request.query_params:
        raise ApiError(
            code="request_validation_failed",
            message="plan-check 不接受浏览器文件路径参数",
            status_code=422,
        )
    return service.plan_check()


@router.post("/export", dependencies=[Depends(require_mutation)])
def export():
    _text, path = service.plan_export()
    return JSONResponse({"path": str(path), "download": path.name})
