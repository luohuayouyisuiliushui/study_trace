"""Authenticated listing and download for Web-created export artifacts."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from study_trace import storage
from study_trace.web_api.errors import ApiError
from study_trace.web_api.security import require_session


router = APIRouter(
    prefix="/api/v1/exports",
    tags=["exports"],
    dependencies=[Depends(require_session)],
)

_KINDS = {".csv": "csv", ".md": "markdown"}


def _export_dir() -> Path:
    return storage.get_data_dir() / "exports"


def _allowed_file(filename: str) -> Path:
    name = str(filename)
    if not name or Path(name).name != name or Path(name).suffix.lower() not in _KINDS:
        raise ApiError(code="export_not_found", message="导出文件不存在", status_code=404)
    candidate = _export_dir() / name
    if not candidate.is_file():
        raise ApiError(code="export_not_found", message="导出文件不存在", status_code=404)
    return candidate


@router.get("")
def list_exports() -> dict[str, list[dict[str, str | int]]]:
    directory = _export_dir()
    items = []
    if directory.is_dir():
        candidates = sorted(
            (item for item in directory.iterdir() if item.is_file()),
            key=lambda item: item.stat().st_mtime_ns,
            reverse=True,
        )
        for item in candidates:
            kind = _KINDS.get(item.suffix.lower())
            if kind:
                items.append({"name": item.name, "kind": kind, "size": item.stat().st_size})
    return {"exports": items}


@router.get("/{filename}")
def download_export(filename: str) -> FileResponse:
    path = _allowed_file(filename)
    media_type = "text/csv; charset=utf-8" if path.suffix.lower() == ".csv" else "text/markdown; charset=utf-8"
    return FileResponse(path, media_type=media_type, filename=path.name)
