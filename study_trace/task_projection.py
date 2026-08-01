"""Shared task-action projection rules.

One seam for the rules that several modules would otherwise interpret
independently: which task-attempt records are effective for the current
catalog revision, and how due review/reinforcement work is ordered.
Daily plan, review queue and progress projections only consume these rules.
"""

from __future__ import annotations

from collections.abc import Iterable

TASK_ATTEMPT_SCHEMA = "task-attempt-v2"
TASK_ATTEMPT_AUTHORITY = "confirmed_closeout_v2"


def task_revision_map(tasks: Iterable[dict]) -> dict[str, int]:
    """Project the authoritative revision per task from the catalog."""
    return {
        str(task["id"]): task["revision"]
        for task in tasks
        if isinstance(task, dict) and task.get("id")
    }


def task_attempt_records(
    records: Iterable[dict],
    *,
    current_task_revisions: dict[str, int] | None = None,
) -> list[dict]:
    """Project effective task-attempt-v2 records for the current revision.

    Applies the shared contract: confirmed closeout authority, the
    task-attempt schema, no revocation, a stable record id and an integer
    revision. With ``current_task_revisions`` stale-revision attempts are
    excluded; without it every integer revision is considered.
    """
    from study_trace.audit_events import effective_records

    attempts = [
        record
        for record in effective_records(records)
        if record.get("type", "study") == "study"
        and record.get("record_schema") == TASK_ATTEMPT_SCHEMA
        and record.get("authority") == TASK_ATTEMPT_AUTHORITY
        and not record.get("completion_revoked")
        and isinstance(record.get("task_revision"), int)
        and not isinstance(record.get("task_revision"), bool)
    ]
    if current_task_revisions is not None:
        attempts = [
            record
            for record in attempts
            if current_task_revisions.get(str(record.get("task_id") or ""))
            == record.get("task_revision")
        ]
    return attempts


def review_priority_key(item: dict) -> tuple:
    """Order due review work: reinforcement first, then due date, then identity.

    Used by both the review queue projection and the daily action selection
    so a new priority rule only needs one implementation.
    """
    return (
        0 if item.get("kind") == "reinforcement" else 1,
        str(item.get("due_date") or ""),
        str(item.get("task_id") or ""),
        str(item.get("dimension") or ""),
        str(item.get("id") or ""),
    )
