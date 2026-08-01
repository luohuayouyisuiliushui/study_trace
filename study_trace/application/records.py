"""Structured record and review operations shared by CLI-parity transports."""

from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path
from typing import Any

from study_trace import analyze, dialogue, review, storage, syllabus
from study_trace.audit_events import (
    EVENT_TYPES,
    append_correction,
    append_revocation,
    effective_records,
    phase_for_task,
)
from study_trace.study_record import build_study_record


ORDINARY_FIELDS = frozenset({
    "type",
    "content",
    "duration_hours",
    "category",
    "stuck_point",
    "next_start",
    "blocks",
    "sleep_hours",
    "mastery",
    "material_type",
    "action_type",
    "v7_task_ref",
    "estimate_minutes",
    "outcome",
    "variance_reason",
    "task_mode",
    "support_level",
    "outcome_summary",
    "evidence",
    "blocker",
    "next_checkpoint",
    "notes",
    "rest_reason",
})

_ASSISTANT_HOURS_UNSET = object()


def list_records() -> list[dict]:
    return effective_records(storage.load_all())


def raw_records() -> list[dict]:
    return storage.load_all()


def history() -> dict[str, list[dict]]:
    physical = raw_records()
    return {
        "records": effective_records(physical),
        "audit_events": [
            record
            for record in physical
            if isinstance(record, dict) and record.get("type") in EVENT_TYPES
        ],
    }


def create_ordinary_record(
    values: dict[str, Any],
    *,
    record_date: str | None = None,
    expected_version: str | None = None,
) -> dict:
    """Save a manual record without granting closeout/checkpoint authority."""
    if not isinstance(values, dict) or not set(values) <= ORDINARY_FIELDS:
        raise ValueError("普通记录包含不允许字段")
    actual = dict(values)
    record_type = actual.pop("type", "study")
    if record_type == "rest":
        allowed = {"rest_reason", "notes"}
        if set(actual) - allowed:
            raise ValueError("休息记录包含学习字段")
        record = {
            "type": "rest",
            "record_id": str(uuid.uuid4()),
            "rest_reason": str(actual.get("rest_reason") or ""),
            "notes": str(actual.get("notes") or ""),
        }
    elif record_type == "study":
        record = build_study_record({
            "type": "study",
            "duration_source": (
                "manual" if actual.get("duration_hours") is not None else None
            ),
            "blocks": [],
            "stuck_point": "无",
            "evidence": [],
            "rest_reason": "",
            **actual,
        })
    else:
        raise ValueError("普通记录 type 必须为 study 或 rest")
    saved = storage.add_record(
        record,
        record_date=record_date,
        expected_version=expected_version,
    )
    try:
        storage.write_marker()
    except Exception:
        pass
    return saved if isinstance(saved, dict) else record


def create_checkin(
    answers: dict[str, Any],
    *,
    confirmed: bool,
    expected_version: str | None = None,
    assistant_hours: float | None | object = _ASSISTANT_HOURS_UNSET,
) -> dict:
    """Persist one reviewed guided-checkin draft under the records ETag."""
    if confirmed is not True:
        raise dialogue.ConfirmationRequired()
    resolved_hours = (
        _today_assistant_hours()
        if assistant_hours is _ASSISTANT_HOURS_UNSET
        else assistant_hours
    )
    checkin = dialogue.DialogueCheckin(
        answers=answers,
        assistant_hours=resolved_hours,
    )
    record = checkin.build_draft()
    saved = storage.add_record(
        record,
        record_date=str(answers.get("record_date") or "") or None,
        expected_version=expected_version,
    )
    try:
        storage.write_marker()
    except Exception:
        pass
    return saved if isinstance(saved, dict) else record


def _today_assistant_hours() -> float | None:
    try:
        value = syllabus.get_today_assistant_time().get("hours")
    except Exception:
        return None
    return (
        float(value)
        if isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value > 0
        else None
    )


def preview_checkin(answers: dict[str, Any]) -> dict:
    """Return conditional questions and the non-authoritative review draft."""
    assistant_hours = _today_assistant_hours()
    checkin = dialogue.DialogueCheckin(
        answers=answers,
        assistant_hours=assistant_hours,
    )
    return {
        "questions": dialogue.get_question_schema(
            answers,
            assistant_hours=assistant_hours,
        ),
        "review": checkin.review(),
    }


def revocation_preview(record_id: str) -> dict:
    """Describe the completion and approval effects before revocation."""
    records = raw_records()
    target = next(
        (
            item
            for item in records
            if isinstance(item, dict) and item.get("record_id") == record_id
        ),
        None,
    )
    if target is None:
        raise ValueError("找不到要撤销的记录")
    try:
        from study_trace.plan_progress import load_plan

        approvals = {int(key) for key in load_plan().get("phase_approvals", {})}
    except (OSError, TypeError, ValueError):
        approvals = set()
    event = append_revocation(
        target,
        "preview",
        records=records,
        approved_phases=approvals,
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


def export_csv_text() -> str:
    return analyze.export_csv(list_records())


def export_csv() -> tuple[str, Path]:
    text = export_csv_text()
    destination = storage.get_data_dir() / "exports"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"study_records_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"
    path.write_text(text, encoding="utf-8-sig")
    return text, path


def due_reviews(
    *,
    catalog_path: Path | str | None = None,
    today: dt.date | None = None,
) -> list[dict]:
    from study_trace.daily_plan import load_catalog

    catalog = load_catalog(catalog_path)
    return review.project_review_queue(
        list_records(),
        catalog["review_policy"],
        today or dt.date.today(),
        current_task_revisions={
            str(task["id"]): task["revision"]
            for task in catalog["tasks"]
            if isinstance(task, dict) and task.get("id")
        },
    )


def save_review(
    values: dict[str, Any],
    *,
    expected_version: str | None = None,
    catalog_path: Path | str | None = None,
) -> dict:
    from study_trace.daily_plan import load_catalog

    catalog = load_catalog(catalog_path)
    records = list_records()
    source = next(
        (
            item
            for item in records
            if item.get("record_id") == values.get("source_record_id")
        ),
        None,
    )
    if source is None:
        raise ValueError("找不到 source_record_id")
    record = review.build_review_record(
        source,
        values["interval_days"],
        values["result"],
        values["evidence"],
        confirmed=values.get("confirmed") is True,
        existing_records=records,
        policy=catalog["review_policy"],
        reviewed_on=values.get("record_date"),
        dimension=values.get("dimension"),
        stage=values.get("stage"),
        action_kind=str(values.get("action_kind") or "review"),
        current_task_revisions={
            str(task["id"]): task["revision"]
            for task in catalog["tasks"]
            if isinstance(task, dict) and task.get("id")
        },
    )
    saved = storage.add_record(
        record,
        record_date=values.get("record_date"),
        expected_version=expected_version,
    )
    return saved if isinstance(saved, dict) else record


__all__ = [
    "append_correction",
    "append_revocation",
    "create_checkin",
    "create_ordinary_record",
    "due_reviews",
    "export_csv",
    "export_csv_text",
    "history",
    "list_records",
    "preview_checkin",
    "raw_records",
    "revocation_preview",
    "save_review",
]
