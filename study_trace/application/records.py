"""Structured record and review operations shared by CLI-parity transports."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from study_trace import analyze, review, storage
from study_trace.audit_events import append_correction, append_revocation, effective_records
from study_trace.study_record import build_study_record


ORDINARY_FIELDS = frozenset({
    "content", "duration_hours", "category", "stuck_point", "next_start", "blocks",
    "sleep_hours", "mastery", "material_type", "action_type", "v7_task_ref",
    "estimate_minutes", "outcome", "variance_reason", "task_mode", "support_level",
    "outcome_summary", "evidence", "blocker", "next_checkpoint", "notes", "rest_reason",
})


def list_records() -> list[dict]:
    return effective_records(storage.load_all())


def create_ordinary_record(values: dict[str, Any], *, record_date: str | None = None) -> dict:
    """Save a manual record without granting closeout/checkpoint authority."""
    if not isinstance(values, dict) or not set(values) <= ORDINARY_FIELDS:
        raise ValueError("普通记录包含不允许字段")
    record = build_study_record({
        "type": "study", "duration_source": "manual" if values.get("duration_hours") is not None else None,
        "blocks": [], "stuck_point": "无", "evidence": [], "rest_reason": "", **values,
    })
    return storage.add_record(record, record_date=record_date)


def create_checkin(values: dict[str, Any], *, record_date: str | None = None) -> dict:
    """Structured non-interactive counterpart to the guided checkin save."""
    return create_ordinary_record(values, record_date=record_date)


def export_csv() -> tuple[str, Path]:
    text = analyze.export_csv(list_records())
    destination = storage.get_data_dir() / "exports"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"study_records_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"
    path.write_text(text, encoding="utf-8-sig")
    return text, path


def due_reviews() -> list[dict]:
    from study_trace.daily_plan import load_catalog
    return review.due_reviews(list_records(), dt.date.today(), load_catalog()["review_policy"])


def save_review(values: dict[str, Any]) -> dict:
    from study_trace.daily_plan import load_catalog
    records = list_records()
    source = next((item for item in records if item.get("record_id") == values.get("source_record_id")), None)
    if source is None:
        raise ValueError("找不到 source_record_id")
    record = review.build_review_record(source, values["interval_days"], values["result"], values["evidence"], confirmed=values.get("confirmed") is True, existing_records=records, policy=load_catalog()["review_policy"], reviewed_on=values.get("record_date"))
    return storage.add_record(record, record_date=values.get("record_date"))


__all__ = ["append_correction", "append_revocation", "create_checkin", "create_ordinary_record", "due_reviews", "export_csv", "list_records", "save_review"]
