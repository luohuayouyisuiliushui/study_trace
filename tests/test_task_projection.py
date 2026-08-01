"""Tests for the shared task-action projection seam."""

import datetime as dt

import pytest

from study_trace import task_projection
from study_trace.task_projection import (
    TASK_ATTEMPT_AUTHORITY,
    TASK_ATTEMPT_SCHEMA,
    project_task_action,
    review_priority_key,
    task_attempt_records,
    task_revision_map,
)


def _task(task_id: str = "phase2-t0-01", revision: int = 2) -> dict:
    return {"id": task_id, "revision": revision, "track": "required"}


def _attempt(
    *,
    task_id: str = "phase2-t0-01",
    task_revision: int = 2,
    record_id: str = "attempt:r1",
    revoked: bool = False,
    schema: str = TASK_ATTEMPT_SCHEMA,
    authority: str = TASK_ATTEMPT_AUTHORITY,
    record_type: str = "study",
) -> dict:
    return {
        "type": record_type,
        "record_id": record_id,
        "record_schema": schema,
        "authority": authority,
        "task_id": task_id,
        "task_revision": task_revision,
        "completion_revoked": revoked,
        "theory_result": "passed",
        "practice_result": "passed",
    }


def test_task_revision_map_projects_authoritative_revision():
    tasks = [_task("a", 1), _task("b", 2), {"id": "", "revision": 3}, "junk"]

    assert task_revision_map(tasks) == {"a": 1, "b": 2}


def test_task_revision_map_accepts_empty_catalog():
    assert task_revision_map([]) == {}


def test_task_attempt_records_keeps_only_confirmed_current_attempts():
    records = [
        _attempt(record_id="current"),
        _attempt(record_id="stale", task_revision=1),
        _attempt(record_id="revoked", revoked=True),
        _attempt(record_id="wrong-schema", schema="task-review-v2"),
        _attempt(record_id="wrong-authority", authority="confirmed_closeout_v1"),
        _attempt(record_id="review-type", record_type="review"),
        _attempt(record_id="string-revision", task_revision="2"),
    ]

    projected = task_attempt_records(
        records, current_task_revisions={"phase2-t0-01": 2}
    )

    assert [record["record_id"] for record in projected] == ["current"]


def test_task_attempt_records_without_revisions_keeps_all_integer_revisions():
    records = [
        _attempt(record_id="r2", task_revision=2),
        _attempt(record_id="r1", task_revision=1),
    ]

    projected = task_attempt_records(records)

    assert {record["record_id"] for record in projected} == {"r1", "r2"}


def test_task_attempt_records_applies_effective_record_projection():
    from study_trace.audit_events import append_revocation

    base = _attempt(record_id="attempt:target")
    revoked = append_revocation("attempt:target", "回归", records=[base])

    projected = task_attempt_records([base, revoked])

    assert projected == []


def test_review_priority_puts_reinforcement_first_then_due_date():
    items = [
        {"id": "a", "kind": "review", "due_date": "2026-08-01", "task_id": "t1", "dimension": "theory"},
        {"id": "b", "kind": "review", "due_date": "2026-07-01", "task_id": "t1", "dimension": "theory"},
        {"id": "c", "kind": "reinforcement", "due_date": "2026-09-01", "task_id": "t1", "dimension": "practice"},
    ]

    ordered = sorted(items, key=review_priority_key)

    assert [item["id"] for item in ordered] == ["c", "b", "a"]


def test_review_priority_key_breaks_ties_deterministically():
    items = [
        {"id": "later", "kind": "review", "due_date": "2026-08-01", "task_id": "t2", "dimension": "practice"},
        {"id": "earlier", "kind": "review", "due_date": "2026-08-01", "task_id": "t1", "dimension": "practice"},
    ]

    ordered = sorted(items, key=review_priority_key)

    assert ordered[0]["id"] == "earlier"


def test_review_priority_key_accepts_missing_optional_fields():
    items = [
        {"id": "legacy-2", "kind": "review", "due_date": "2026-08-02"},
        {"id": "legacy-1", "kind": "review", "due_date": "2026-08-01"},
    ]

    ordered = sorted(items, key=review_priority_key)

    assert [item["id"] for item in ordered] == ["legacy-1", "legacy-2"]


def test_task_action_projection_owns_cursor_progress_review_and_action():
    task = {
        "id": "phase2-t0-01",
        "revision": 2,
        "track": "required",
        "execution_model": "checkpoint-closure-v1",
        "checkpoints": [
            {
                "id": "phase2-t0-01-cp01",
                "title": "启动线程",
                "practice": "独立启动并回收一个线程。",
            }
        ],
    }
    catalog = {
        "tasks": [task],
        "review_policy": {
            "dimensions": ["theory", "practice"],
            "pass_intervals_days": [1, 3, 7, 14, 30],
            "failure_action": "reinforcement",
            "daily_priority_limit": 1,
        },
    }

    projection = project_task_action(
        catalog,
        [],
        today=dt.date(2026, 8, 2),
        readiness="normal",
        stop_at=None,
        track="required",
    )

    assert projection["cursor"]["task"]["id"] == task["id"]
    assert projection["progress"]["required"] == {
        "done": 0,
        "total": 1,
        "complete": False,
    }
    assert projection["review_queue"] == []
    assert projection["current_action"]["focus_step"]["id"] == "phase2-t0-01-cp01"
    assert projection["current_action"]["current_action"] == "独立启动并回收一个线程。"
