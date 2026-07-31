"""Application services for current evidence and confirmed closeout."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from study_trace import closeout as closeout_domain
from study_trace import green, storage
from study_trace.application.daily import get_daily_plan, require_current_card
from study_trace.versioning import require_if_match, resource_etag, value_etag
from study_trace.workspace import DEFAULT_WORK_ROOT, PracticeWorkspace, WorkspaceError


def _current_card() -> dict:
    return require_current_card(get_daily_plan())


def _work_root(card: dict) -> Path:
    return Path(card.get("workspace_root") or DEFAULT_WORK_ROOT)


def _current_evidence(card: dict) -> Path:
    task = card.get("task") or card
    checkpoint = card.get("current_checkpoint") or {}
    evidence = str(checkpoint.get("evidence") or "").strip()
    if not evidence:
        raise WorkspaceError("当前检查点没有声明 evidence 文件")
    workspace = PracticeWorkspace(_work_root(card))
    candidate = workspace.task_dir(task) / evidence
    normalized = workspace.validate_declared_evidence(
        task,
        [str(candidate)],
        checkpoint_id=str(checkpoint.get("id") or ""),
    )[0]
    path = Path(normalized)
    if not workspace.is_green_path(path):
        raise WorkspaceError(f"当前检查点证据不是 Green 路径: {path}")
    return path


def read_current_evidence() -> dict[str, Any]:
    card = _current_card()
    path = _current_evidence(card)
    exists = path.is_file()
    text = path.read_text(encoding="utf-8", errors="replace") if exists else ""
    return {
        "path": str(path),
        "exists": exists,
        "text": text,
        "version": resource_etag(path),
    }


def write_current_evidence(text: str, *, expected_version: str | None) -> dict[str, Any]:
    if not isinstance(text, str):
        raise WorkspaceError("Green 证据必须是文本")
    if len(text) > green.MAX_EVIDENCE_CHARS:
        raise WorkspaceError(
            f"Green 证据不能超过 {green.MAX_EVIDENCE_CHARS} 个字符"
        )
    card = _current_card()
    path = _current_evidence(card)
    handle = storage._acquire_write_lock()
    try:
        require_if_match(expected_version, resource_etag(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        storage.atomic_write(path, text)
    finally:
        storage._release_write_lock(handle)
    return read_current_evidence()


def verify_current_checkpoint() -> dict:
    card = _current_card()
    task = card.get("task") or card
    checkpoint = card.get("current_checkpoint") or {}
    path = _current_evidence(card)
    return green.verify_task(
        task,
        str(checkpoint.get("id") or ""),
        [str(path)],
        _work_root(card),
    )


def current_plan_version() -> str:
    return value_etag(get_daily_plan())


def _draft_path(draft_id: str) -> Path:
    try:
        normalized = str(uuid.UUID(str(draft_id)))
    except (ValueError, AttributeError) as error:
        raise closeout_domain.CloseoutError("草稿 ID 无效") from error
    return storage.get_data_dir() / "checkin-drafts" / f"{normalized}.json"


def _public_draft(draft: dict) -> dict:
    public = {key: value for key, value in draft.items() if key != "source_bundle"}
    sync = public.get("joplin_sync")
    if isinstance(sync, dict) and sync.get("state") not in {"appended", "not_requested"}:
        public["joplin_sync"] = {
            "state": sync.get("state"),
            "error": "Joplin 服务不可用" if sync.get("state") == "unavailable" else "Joplin 同步失败",
        }
    return public


def prepare_current_closeout(*, use_ai: bool) -> dict:
    card = _current_card()
    prepared = closeout_domain.prepare_closeout(
        card,
        use_ai=use_ai,
        work_root=_work_root(card),
    )
    path = Path(prepared["draft_path"])
    return {
        "draft": _public_draft(prepared["draft"]),
        "draft_path": path,
        "version": resource_etag(path),
    }


def recover_draft(draft_id: str) -> dict:
    path = _draft_path(draft_id)
    draft = closeout_domain.load_draft(path)
    return {
        "draft": _public_draft(draft),
        "draft_path": path,
        "version": resource_etag(path),
    }


def discard_draft(
    draft_id: str,
    *,
    expected_version: str | None,
) -> None:
    path = _draft_path(draft_id)
    require_if_match(expected_version, resource_etag(path))
    closeout_domain.load_draft(path)
    path.unlink()


def confirm_current_closeout(
    draft_id: str,
    updates: dict[str, Any],
    *,
    expected_version: str | None,
) -> dict:
    card = _current_card()
    path = _draft_path(draft_id)
    require_if_match(expected_version, resource_etag(path))
    draft = closeout_domain.load_draft(path)
    checkpoint = card.get("current_checkpoint") or {}
    task = card.get("task") or card
    if (
        draft.get("task_id") != task.get("id")
        or draft.get("checkpoint_id") != checkpoint.get("id")
    ):
        raise closeout_domain.CloseoutError(
            "草稿不再对应当前执行卡，请重新生成收尾草稿"
        )
    allowed = {
        "outcome",
        "outcome_summary",
        "blocker",
        "support_level",
        "theory_gate_passed",
        "theory_notes",
    }
    draft.update({key: value for key, value in updates.items() if key in allowed})
    draft["evidence"] = [str(_current_evidence(card))]
    receipt = closeout_domain.confirm_closeout(
        draft,
        card,
        confirmed=updates.get("confirmed") is True,
        work_root=_work_root(card),
        draft_path=path,
    )
    return {
        **receipt,
        "draft": _public_draft(receipt["draft"]),
        "draft_path": path,
        "version": resource_etag(path),
    }
