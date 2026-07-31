"""Plan read models and Web-scoped export."""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from study_trace.application import analysis as service
from study_trace.web_api.security import require_session
router = APIRouter(prefix="/api/v1/plan", tags=["plan"], dependencies=[Depends(require_session)])
@router.get("")
def plan(): return service.plan()
@router.get("/check")
def check(source_dir: str | None = None): return service.plan_check(source_dir)
@router.get("/export")
def export():
    _text, path = service.plan_export(); return JSONResponse({"path": str(path), "download": path.name})
