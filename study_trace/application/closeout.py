"""Application services for current evidence and confirmed closeout."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from study_trace import closeout as closeout_domain
from study_trace import green, session_timer, storage, task_evidence
from study_trace.application.daily import get_daily_plan, require_current_card
from study_trace.daily_plan import DailyPlanError
from study_trace.versioning import require_if_match, resource_etag, value_etag
from study_trace.workspace import DEFAULT_WORK_ROOT, PracticeWorkspace, WorkspaceError


def _current_card(**plan_kwargs) -> dict:
    plan = get_daily_plan(**plan_kwargs)
    card = require_current_card(plan)
    if plan.get("catalog_revision") and not card.get("catalog_revision"):
        card = {**card, "catalog_revision": plan["catalog_revision"]}
    return card


def _work_root(card: dict) -> Path:
    return Path(card.get("workspace_root") or DEFAULT_WORK_ROOT)


def _require_task_action(card: dict) -> dict:
    if card.get("kind") in {"review", "reinforcement"}:
        raise DailyPlanError("复习动作必须通过复习确认入口保存")
    return card


def _action_identity(card: dict) -> dict[str, str]:
    focus = card.get("focus_step") or {}
    return {
        "action_id": str(card.get("action_id") or ""),
        "execution_model": str(card.get("execution_model") or ""),
        "focus_step_id": str(focus.get("id") if isinstance(focus, dict) else ""),
    }


def _current_evidence(card: dict) -> Path:
    _require_task_action(card)
    task = card.get("task") or card
    workspace = PracticeWorkspace(_work_root(card))
    if card.get("execution_model") == task_evidence.CAPABILITY_MODEL:
        gate = task.get("capability_gate")
        evidence = str(
            gate.get("evidence_file") if isinstance(gate, dict) else ""
        ).strip()
        if not evidence:
            raise WorkspaceError("当前任务没有声明 task evidence 文件")
        path = workspace.declared_output_path(task, evidence)
        if not workspace.is_green_path(path):
            raise WorkspaceError(f"当前任务证据不是 Green 路径: {path}")
        return path
    checkpoint = card.get("current_checkpoint") or {}
    evidence = str(checkpoint.get("evidence") or "").strip()
    if not evidence:
        raise WorkspaceError("当前检查点没有声明 evidence 文件")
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
    card = _require_task_action(_current_card())
    path = _current_evidence(card)
    exists = path.is_file()
    text = path.read_text(encoding="utf-8", errors="replace") if exists else ""
    return {
        "path": str(path),
        "exists": exists,
        "text": text,
        "version": resource_etag(path),
        **_action_identity(card),
    }


def write_current_evidence(text: str, *, expected_version: str | None) -> dict[str, Any]:
    if not isinstance(text, str):
        raise WorkspaceError("Green 证据必须是文本")
    if len(text) > green.MAX_EVIDENCE_CHARS:
        raise WorkspaceError(
            f"Green 证据不能超过 {green.MAX_EVIDENCE_CHARS} 个字符"
        )
    card = _require_task_action(_current_card())
    path = _current_evidence(card)
    handle = storage._acquire_write_lock()
    try:
        require_if_match(expected_version, resource_etag(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        storage.atomic_write(path, text)
    finally:
        storage._release_write_lock(handle)
    return read_current_evidence()


def _verify_card(card: dict) -> dict:
    task = card.get("task") or card
    if card.get("execution_model") == task_evidence.CAPABILITY_MODEL:
        identity = _action_identity(card)
        timer = session_timer.status()
        session = timer.get("last_session") if timer.get("state") == "idle" else timer
        if not isinstance(session, dict):
            return {
                "status": "missing",
                "errors": ["没有可验证的计时会话"],
                **identity,
            }
        try:
            result = task_evidence.collect_task_evidence(
                task, card, _work_root(card), session
            )
        except task_evidence.TaskEvidenceError as error:
            return {
                "status": "missing",
                "errors": [str(error)],
                **identity,
            }
        errors = list(result.get("errors") or [])
        return {
            **result,
            "status": (
                "pass"
                if result.get("practice_passed") is True and not errors
                else "missing"
            ),
            "errors": errors,
            **identity,
        }
    checkpoint = card.get("current_checkpoint") or {}
    path = _current_evidence(card)
    return {
        **green.verify_task(
            task,
            str(checkpoint.get("id") or ""),
            [str(path)],
            _work_root(card),
        ),
        **_action_identity(card),
    }


def verify_current_checkpoint() -> dict:
    return _verify_card(_require_task_action(_current_card()))


def verify_selected_checkpoint(
    *,
    task_override: str | None = None,
    checkpoint_id: str | None = None,
    track: str = "required",
    catalog_path: Path | str | None = None,
    work_root: Path | str | None = None,
) -> dict:
    """Verify the server-selected checkpoint with optional CLI selectors."""
    card = _require_task_action(
        _current_card(
            task_override=task_override,
            track=track,
            catalog_path=catalog_path,
            work_root=work_root,
        )
    )
    if card.get("execution_model") == task_evidence.CAPABILITY_MODEL:
        current = str((card.get("focus_step") or {}).get("id") or "")
    else:
        current = str((card.get("current_checkpoint") or {}).get("id") or "")
    if checkpoint_id and checkpoint_id != current:
        raise DailyPlanError(f"不能跳过当前动作来源 {current}")
    return _verify_card(card)


def prepare_cli_closeout(
    *,
    use_ai: bool,
    task_override: str | None = None,
    track: str = "required",
    catalog_path: Path | str | None = None,
    output: Path | str | None = None,
) -> dict:
    """Prepare a CLI closeout through the same current-card use case."""
    card = _require_task_action(
        _current_card(
            task_override=task_override,
            track=track,
            catalog_path=catalog_path,
        )
    )
    return closeout_domain.prepare_closeout(
        card,
        use_ai=use_ai,
        output=output,
        work_root=_work_root(card),
    )


def confirm_cli_closeout(
    draft_path: Path | str,
    updates: dict[str, Any],
    *,
    confirmed: bool,
    catalog_path: Path | str | None = None,
    record_date: str | None = None,
) -> dict:
    """Confirm a CLI draft after reloading the authoritative current card."""
    if confirmed is not True:
        raise closeout_domain.CloseoutError("保存需要显式确认")
    draft = closeout_domain.load_draft(draft_path)
    capability = draft.get("execution_model") == task_evidence.CAPABILITY_MODEL
    allowed = (
        {
            "outcome_summary",
            "blocker",
            "next_action",
            "support_level",
            "theory_gate_passed",
            "theory_notes",
            "prediction",
            "observation",
            "conclusion",
            "generative_help_used",
        }
        if capability
        else {
            "outcome",
            "outcome_summary",
            "blocker",
            "next_checkpoint",
            "support_level",
            "theory_gate_passed",
            "evidence",
        }
    )
    incompatible = {
        key for key, value in updates.items() if key not in allowed and value is not None
    }
    if incompatible:
        raise closeout_domain.CloseoutError(
            "当前执行模型不允许字段: " + ", ".join(sorted(incompatible))
        )
    draft.update(
        {
            key: value
            for key, value in updates.items()
            if key in allowed and value is not None
        }
    )

    from study_trace.daily_plan import load_catalog

    catalog = load_catalog(catalog_path)
    task = next(
        (item for item in catalog["tasks"] if item["id"] == draft.get("task_id")),
        None,
    )
    if task is None:
        raise closeout_domain.CloseoutError("草稿任务不在当前任务图中")
    card = _current_card(
        task_override=task["id"],
        track=task.get("track", "required"),
        catalog_path=catalog_path,
    )
    card_matches = (
        card.get("id") == draft.get("task_id")
        and (
            card.get("action_id") == draft.get("action_id")
            if capability
            else (card.get("current_checkpoint") or {}).get("id")
            == draft.get("checkpoint_id")
        )
    )
    if not card_matches:
        raise closeout_domain.CloseoutError(
            "草稿不再对应当前执行卡，请重新生成收尾草稿"
        )
    return closeout_domain.confirm_closeout(
        draft,
        card,
        confirmed=True,
        record_date=record_date,
        draft_path=draft_path,
        work_root=_work_root(card),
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
    card = _require_task_action(_current_card())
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
    card = _require_task_action(_current_card())
    path = _draft_path(draft_id)
    require_if_match(expected_version, resource_etag(path))
    draft = closeout_domain.load_draft(path)
    task = card.get("task") or card
    capability = card.get("execution_model") == task_evidence.CAPABILITY_MODEL
    if draft.get("task_id") != task.get("id") or (
        draft.get("action_id") != card.get("action_id")
        if capability
        else draft.get("checkpoint_id")
        != (card.get("current_checkpoint") or {}).get("id")
    ):
        raise closeout_domain.CloseoutError(
            "草稿不再对应当前执行卡，请重新生成收尾草稿"
        )
    allowed = (
        {
            "confirmed",
            "outcome_summary",
            "blocker",
            "next_action",
            "support_level",
            "theory_gate_passed",
            "theory_notes",
            "prediction",
            "observation",
            "conclusion",
            "generative_help_used",
        }
        if capability
        else {
            "confirmed",
            "outcome",
            "outcome_summary",
            "blocker",
            "support_level",
            "theory_gate_passed",
            "theory_notes",
        }
    )
    incompatible = {
        key for key, value in updates.items() if key not in allowed and value is not None
    }
    if incompatible:
        raise closeout_domain.CloseoutError(
            "当前执行模型不允许字段: " + ", ".join(sorted(incompatible))
        )
    draft.update({key: value for key, value in updates.items() if key in allowed})
    if not capability:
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
