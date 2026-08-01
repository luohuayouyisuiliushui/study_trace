"""Canonical construction and projections for confirmed study records."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any


RETIRED_STATUS_FIELDS = frozenset(
    {
        "status",
        "status_done",
        "status_green",
        "status_blocked",
        "status_next",
        "status_must",
        "status_should",
        "status_could",
        "must_status",
    }
)


def normalize_study_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Copy one study record into the current status-free representation."""
    if not isinstance(record, Mapping):
        raise TypeError("study record 必须是对象")
    if record.get("type", "study") != "study":
        raise ValueError("normalize_study_record 只接受 study 记录")

    normalized = {
        key: value
        for key, value in record.items()
        if key not in RETIRED_STATUS_FIELDS
    }
    normalized["type"] = "study"
    normalized.setdefault("record_id", str(uuid.uuid4())[:8])

    for field in ("blocks", "evidence", "material_type", "action_type"):
        value = normalized.get(field)
        if isinstance(value, list):
            normalized[field] = value.copy()
    results = normalized.get("checkpoint_results")
    if isinstance(results, dict):
        normalized["checkpoint_results"] = results.copy()
    return normalized


def build_study_record(
    values: Mapping[str, Any] | None = None,
    /,
    **overrides: Any,
) -> dict[str, Any]:
    """Build one new study record through the canonical normalizer."""
    merged: dict[str, Any] = dict(values or {})
    merged.update(overrides)
    merged["type"] = "study"
    return normalize_study_record(merged)


def daily_log_projection(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return only facts rendered in the generated Markdown daily log."""
    return {
        "duration_hours": record.get("duration_hours"),
        "blocks": record.get("blocks"),
        "content": record.get("content"),
        "category": record.get("category"),
        "stuck_point": record.get("stuck_point"),
        "next_start": record.get("next_start"),
        "outcome": record.get("outcome"),
        "outcome_summary": record.get("outcome_summary"),
        "evidence": record.get("evidence"),
        "task_mode": record.get("task_mode"),
        "support_level": record.get("support_level"),
        "notes": record.get("notes"),
    }
