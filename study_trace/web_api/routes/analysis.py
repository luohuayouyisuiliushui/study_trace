"""Authenticated analysis read models and Web-scoped report export."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from study_trace.application import analysis as service
from study_trace.web_api.security import require_mutation, require_session


router = APIRouter(
    prefix="/api/v1/analysis",
    tags=["analysis"],
    dependencies=[Depends(require_session)],
)


@router.get("/overview")
def overview(days: int | None = None):
    return service.overview(days)


@router.get("/weekly")
def weekly():
    return service.weekly()


@router.get("/monthly")
def monthly():
    return service.monthly()


@router.get("/trends")
def trends():
    return service.trends()


@router.post("/summary", dependencies=[Depends(require_mutation)])
def summary():
    return service.summary()


@router.get("/syllabus")
def syllabus():
    return service.syllabus()


@router.post("/report", dependencies=[Depends(require_mutation)])
def report():
    _text, path = service.report()
    return JSONResponse({"path": str(path), "download": path.name})
