"""Authoritative lifecycle rules for confirmed closeouts and audit events.

Transport adapters may own how a draft id, ETag, or current card is loaded.
This module owns the domain contract after those inputs are available:
draft/action correspondence, execution-model field allowlists, confirmed
closeout persistence, append-only corrections, revocations, and the effective
record projection consumed by read models.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from study_trace import closeout as closeout_workflow
from study_trace import storage, task_evidence
from study_trace.audit_events import (
    EVENT_TYPES,
    append_correction as _append_correction,
    append_revocation as _append_revocation,
    effective_records as _effective_records,
    phase_for_task,
)


CHECKPOINT_MODEL = "checkpoint-closure-v1"

_CAPABILITY_UPDATE_FIELDS = frozenset(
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
)
_CHECKPOINT_UPDATE_FIELDS = frozenset(
    {
        "outcome",
        "outcome_summary",
        "blocker",
        "next_checkpoint",
        "support_level",
        "theory_gate_passed",
        "theory_notes",
        "evidence",
    }
)


def execution_model(draft: Mapping[str, Any], card: Mapping[str, Any]) -> str:
    """Resolve the closeout execution model from the current card and draft."""
    task = card.get("task") if isinstance(card.get("task"), Mapping) else {}
    if (
        card.get("execution_model") == task_evidence.CAPABILITY_MODEL
        or draft.get("execution_model") == task_evidence.CAPABILITY_MODEL
        or task.get("execution_model") == task_evidence.CAPABILITY_MODEL
    ):
        return task_evidence.CAPABILITY_MODEL
    return CHECKPOINT_MODEL


def allowed_update_fields(model: str, *, include_confirmed: bool = False) -> frozenset[str]:
    """Return the human-editable draft fields for one execution model."""
    fields = (
        _CAPABILITY_UPDATE_FIELDS
        if model == task_evidence.CAPABILITY_MODEL
        else _CHECKPOINT_UPDATE_FIELDS
    )
    if include_confirmed:
        return frozenset({*fields, "confirmed"})
    return fields


def merge_draft_updates(
    draft: Mapping[str, Any],
    updates: Mapping[str, Any],
    *,
    model: str,
    ignore_none: bool,
    include_confirmed: bool = False,
) -> dict:
    """Apply only fields allowed by the execution-model contract."""
    if not isinstance(updates, Mapping):
        raise closeout_workflow.CloseoutError("收尾更新必须是对象")
    allowed = allowed_update_fields(model, include_confirmed=include_confirmed)
    incompatible = {
        key for key, value in updates.items() if key not in allowed and value is not None
    }
    if incompatible:
        raise closeout_workflow.CloseoutError(
            "当前执行模型不允许字段: " + ", ".join(sorted(incompatible))
        )
    merged = dict(draft)
    merged.update(
        {
            key: value
            for key, value in updates.items()
            if key in allowed and (value is not None or not ignore_none)
        }
    )
    merged.pop("confirmed", None)
    return merged


def require_draft_matches_card(draft: Mapping[str, Any], card: Mapping[str, Any]) -> None:
    """Reject stale drafts before they can create an authoritative record."""
    task = card.get("task") if isinstance(card.get("task"), Mapping) else card
    if draft.get("task_id") != task.get("id"):
        raise closeout_workflow.CloseoutError("草稿不再对应当前执行卡，请重新生成收尾草稿")

    model = execution_model(draft, card)
    if model == task_evidence.CAPABILITY_MODEL:
        if (
            draft.get("schema_version") != 2
            or draft.get("task_revision") != task.get("revision")
            or draft.get("catalog_revision") != card.get("catalog_revision")
            or draft.get("action_id") != card.get("action_id")
        ):
            raise closeout_workflow.CloseoutError(
                "草稿不再对应当前任务动作或版本，请重新生成收尾草稿"
            )
        return

    current_checkpoint = card.get("current_checkpoint") or {}
    if draft.get("checkpoint_id") != current_checkpoint.get("id"):
        raise closeout_workflow.CloseoutError("草稿不再对应当前执行卡，请重新生成收尾草稿")
    if (
        card.get("action_id")
        and draft.get("action_id")
        and draft.get("action_id") != card.get("action_id")
    ):
        raise closeout_workflow.CloseoutError("草稿不再对应当前执行卡，请重新生成收尾草稿")


def confirm_closeout_draft(
    draft: Mapping[str, Any],
    card: Mapping[str, Any],
    updates: Mapping[str, Any],
    *,
    confirmed: bool,
    work_root: Path,
    record_date: str | None = None,
    draft_path: Path | str | None = None,
    sync_joplin: bool = True,
    ignore_none_updates: bool = False,
    current_evidence: Iterable[str] | None = None,
) -> dict:
    """Merge, validate, persist, and receipt one confirmed closeout draft."""
    if confirmed is not True:
        raise closeout_workflow.CloseoutError("保存需要显式确认")
    model = execution_model(draft, card)
    merged = merge_draft_updates(
        draft,
        updates,
        model=model,
        ignore_none=ignore_none_updates,
        include_confirmed=True,
    )
    if current_evidence is not None and model != task_evidence.CAPABILITY_MODEL:
        merged["evidence"] = [str(item) for item in current_evidence]
    require_draft_matches_card(merged, card)
    return closeout_workflow.confirm_closeout(
        merged,
        dict(card),
        confirmed=True,
        record_date=record_date,
        work_root=work_root,
        sync_joplin=sync_joplin,
        draft_path=draft_path,
    )


def effective_records(records: Iterable[dict]) -> list[dict]:
    """Project physical records through closeout correction/revocation events."""
    return _effective_records(records)


def append_correction(
    target: str | Mapping[str, Any],
    changes: Mapping[str, Any],
    reason: str,
    *,
    records: list[dict] | None = None,
    expected_version: str | None = None,
) -> dict:
    """Append one allowlisted correction through the closeout lifecycle."""
    return _append_correction(
        target,
        changes,
        reason,
        records=records,
        expected_version=expected_version,
    )


def _target_record(records: Iterable[dict], record_id: str) -> dict:
    for item in records:
        if isinstance(item, dict) and item.get("record_id") == record_id:
            return item
    raise ValueError("找不到要撤销的记录")


def preview_revocation(
    record_id: str,
    *,
    records: list[dict] | None = None,
    approved_phases: set[int] | None = None,
) -> dict:
    """Describe the visible impact of revoking a confirmed closeout."""
    physical = list(records) if records is not None else storage.load_all()
    target = _target_record(physical, record_id)
    event = _append_revocation(
        target,
        "preview",
        records=physical,
        approved_phases=approved_phases or set(),
    )
    phase_id = phase_for_task(str(target.get("task_id") or ""))
    return {
        "record_id": record_id,
        "task_id": str(target.get("task_id") or ""),
        "impact": {
            "checkpoint_id": str(target.get("checkpoint_id") or ""),
            "checkpoint_will_reopen": True,
            "phase_id": phase_id,
            "reapproval_required": bool(event.get("reapproval_required")),
        },
    }


def append_revocation(
    target: str | Mapping[str, Any],
    reason: str,
    *,
    checkpoint_confirmation: str | None = None,
    records: list[dict] | None = None,
    approved_phases: set[int] | None = None,
    expected_version: str | None = None,
) -> dict:
    """Append one confirmed closeout revocation after matching user input."""
    if checkpoint_confirmation is not None:
        physical = list(records) if records is not None else storage.load_all()
        record_id = (
            str(target.get("record_id") or "")
            if isinstance(target, Mapping)
            else str(target)
        )
        target_record = _target_record(physical, record_id)
        if checkpoint_confirmation != str(target_record.get("checkpoint_id") or ""):
            raise ValueError("撤销需要输入匹配的检查点 ID")
    return _append_revocation(
        target,
        reason,
        records=records,
        approved_phases=approved_phases,
        expected_version=expected_version,
    )


__all__ = [
    "EVENT_TYPES",
    "allowed_update_fields",
    "append_correction",
    "append_revocation",
    "confirm_closeout_draft",
    "effective_records",
    "execution_model",
    "merge_draft_updates",
    "preview_revocation",
    "require_draft_matches_card",
]
