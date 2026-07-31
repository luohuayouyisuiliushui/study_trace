"""Append-only corrections, revocations, and their derived record projection."""

from __future__ import annotations

import copy
import datetime as dt
import uuid
from collections.abc import Iterable, Mapping
from typing import Any

from study_trace import storage


CORRECTION_TYPE = "record_correction"
REVOCATION_TYPE = "closeout_revocation"
CORRECTION_AUTHORITY = "confirmed_correction_v1"
REVOCATION_AUTHORITY = "confirmed_revocation_v1"
EVENT_TYPES = frozenset({CORRECTION_TYPE, REVOCATION_TYPE})
ORDINARY_CHANGE_FIELDS = frozenset({
    "date", "content", "category", "blocks", "stuck_point", "next_start",
    "task_mode", "support_level", "notes", "estimate_minutes", "variance_reason",
    "outcome", "outcome_summary", "blocker", "next_checkpoint", "duration_hours",
})
CLOSEOUT_CHANGE_FIELDS = frozenset({"outcome_summary", "blocker", "notes"})


class AuditEventError(ValueError):
    """An append-only audit operation violates its explicit contract."""


def phase_for_task(task_id: str) -> int | None:
    """Return the only phase identity inferable from the stable task ID."""
    lowered = str(task_id).lower()
    return 2 if lowered.startswith("phase2-") or lowered.startswith("phase-2") else None


def _base_records(records: Iterable[dict]) -> dict[str, dict]:
    return {
        str(record.get("record_id")): record
        for record in records
        if isinstance(record, dict)
        and record.get("type") not in EVENT_TYPES
        and str(record.get("record_id") or "")
    }


def _target(target: str | Mapping[str, Any], records: Iterable[dict] | None) -> dict:
    if isinstance(target, Mapping):
        value = dict(target)
    else:
        source = list(records) if records is not None else storage.load_all()
        value = _base_records(source).get(str(target), {})
    if not value or value.get("type") in EVENT_TYPES:
        raise AuditEventError("修正或撤销必须指向已有基础记录")
    if not str(value.get("record_id") or ""):
        raise AuditEventError("目标记录缺少 record_id")
    return value


def _event_id() -> str:
    return f"audit:{uuid.uuid4()}"


def _append(event: dict, records: list[dict] | None) -> dict:
    if records is not None:
        return event
    return storage.add_record(event)


def append_correction(
    target: str | Mapping[str, Any],
    changes: Mapping[str, Any],
    reason: str,
    *,
    records: list[dict] | None = None,
) -> dict:
    """Append a field-allowlisted correction without replacing its target."""
    base = _target(target, records)
    if not isinstance(changes, Mapping) or not changes:
        raise AuditEventError("修正必须包含至少一个允许字段")
    allowed = (
        CLOSEOUT_CHANGE_FIELDS
        if base.get("authority") == storage.CONFIRMED_CLOSEOUT_AUTHORITY
        else ORDINARY_CHANGE_FIELDS
    )
    keys = set(changes)
    if not keys <= allowed:
        raise AuditEventError("修正包含不允许或不可变更字段")
    if (
        "duration_hours" in keys
        and base.get("duration_source") == "study_trace_timer"
    ):
        raise AuditEventError("计时器派生的 duration_hours 不可修正")
    if not isinstance(reason, str) or not reason.strip():
        raise AuditEventError("修正原因不能为空")
    event = {
        "type": CORRECTION_TYPE,
        "authority": CORRECTION_AUTHORITY,
        "record_id": _event_id(),
        "target_record_id": str(base["record_id"]),
        "changes": copy.deepcopy(dict(changes)),
        "reason": reason.strip(),
        "date": dt.date.today().isoformat(),
        "created_at": dt.datetime.now().astimezone().isoformat(),
    }
    return _append(event, records)


def append_revocation(
    target: str | Mapping[str, Any],
    reason: str,
    *,
    records: list[dict] | None = None,
    approved_phases: set[int] | None = None,
) -> dict:
    """Append one revocation for a confirmed closeout, rejecting duplicates."""
    source = records if records is not None else storage.load_all()
    base = _target(target, source)
    if base.get("authority") != storage.CONFIRMED_CLOSEOUT_AUTHORITY:
        raise AuditEventError("只能撤销已确认的 closeout 记录")
    target_id = str(base["record_id"])
    if any(
        isinstance(item, dict)
        and item.get("type") == REVOCATION_TYPE
        and item.get("target_record_id") == target_id
        for item in source
    ):
        raise AuditEventError("该 closeout 已经撤销")
    if not isinstance(reason, str) or not reason.strip():
        raise AuditEventError("撤销原因不能为空")
    phase = phase_for_task(str(base.get("task_id") or ""))
    if approved_phases is None:
        try:
            from study_trace.plan_progress import load_plan
            approved_phases = {int(key) for key in load_plan().get("phase_approvals", {})}
        except (OSError, ValueError):
            approved_phases = set()
    event = {
        "type": REVOCATION_TYPE,
        "authority": REVOCATION_AUTHORITY,
        "record_id": _event_id(),
        "target_record_id": target_id,
        "task_id": str(base.get("task_id") or ""),
        "checkpoint_id": str(base.get("checkpoint_id") or ""),
        "reason": reason.strip(),
        "date": dt.date.today().isoformat(),
        "created_at": dt.datetime.now().astimezone().isoformat(),
        "reapproval_required": bool(phase is not None and phase in approved_phases),
    }
    return _append(event, records)


def effective_records(records: Iterable[dict]) -> list[dict]:
    """Project base records with corrections and revocation completion effects.

    Events remain in the physical log for audit history, while callers receive
    only base records. Revoked closeouts stay visible but cannot contribute a
    completed checkpoint to any derived progress projection.
    """
    items = [item for item in records if isinstance(item, dict)]
    bases = _base_records(items)
    corrected = {key: copy.deepcopy(value) for key, value in bases.items()}
    revoked: dict[str, bool] = {}
    for item in reversed(items):
        target_id = str(item.get("target_record_id") or "")
        if item.get("type") == CORRECTION_TYPE and target_id in corrected:
            changes = item.get("changes")
            if isinstance(changes, dict):
                corrected[target_id].update(copy.deepcopy(changes))
        elif item.get("type") == REVOCATION_TYPE and target_id in corrected:
            revoked[target_id] = bool(item.get("reapproval_required"))
    result: list[dict] = []
    for item in items:
        record_id = str(item.get("record_id") or "")
        if item.get("type") not in EVENT_TYPES and not record_id:
            # Historic records can remain analyzable even though they cannot
            # be targeted by a new append-only event.
            result.append(copy.deepcopy(item))
            continue
        if record_id not in corrected:
            continue
        projected = corrected.pop(record_id)
        if record_id in revoked:
            projected["completion_revoked"] = True
            projected["reapproval_required"] = revoked[record_id]
        result.append(projected)
    return result
