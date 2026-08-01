"""Shared task-action projection rules.

One seam for the rules that several modules would otherwise interpret
independently: which task-attempt records are effective for the current
catalog revision, and how due review/reinforcement work is ordered.
Daily plan, review queue and progress projections only consume these rules.
"""

from __future__ import annotations

from collections.abc import Iterable
import datetime as dt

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


def project_task_action(
    catalog: dict,
    records: Iterable[dict],
    *,
    today: dt.date,
    readiness: str,
    stop_at: str | None,
    task_override: str | None = None,
    track: str = "required",
    now: dt.datetime | None = None,
) -> dict:
    """Project the effective task state, progress, review queue, and one action.

    This is the task-action seam.  It is the only interface an execution
    adapter needs to learn: catalog revisions and revocations are applied
    before task state, review priority, focus step, current action, and
    progress are derived together.
    """
    from study_trace import actions, execution, review

    tasks = [task for task in catalog.get("tasks", []) if isinstance(task, dict)]
    actual_records = list(records)
    current_revisions = task_revision_map(tasks)
    state = execution.catalog_state(
        tasks,
        actual_records,
        task_override=task_override,
        track=track,
    )
    task_states = [execution.project_task_state(task, actual_records) for task in tasks]
    review_queue = review.project_review_queue(
        actual_records,
        catalog.get("review_policy", {}),
        today,
        current_task_revisions=current_revisions,
    )
    current_action = actions.select_action(
        catalog,
        task_states,
        review_queue=review_queue,
        readiness=readiness,
        stop_at=stop_at,
        today=today,
        track=track,
        now=now,
    )
    return {
        **state,
        "task_revisions": current_revisions,
        "effective_attempts": task_attempt_records(
            actual_records,
            current_task_revisions=current_revisions,
        ),
        "task_states": task_states,
        "review_queue": review_queue,
        "current_action": current_action,
    }
