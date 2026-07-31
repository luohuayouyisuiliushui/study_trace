"""Derive phase-2 task and checkpoint progress from confirmed study records."""

from __future__ import annotations

from collections.abc import Iterable


OUTCOMES = {"done", "partial", "deferred", "blocked"}


def task_checkpoints(task: dict) -> list[dict]:
    checkpoints = task.get("checkpoints")
    if isinstance(checkpoints, list) and checkpoints:
        return checkpoints
    return [
        {"id": f"{task['id']}-cp{index:02d}", "title": str(step)}
        for index, step in enumerate(task.get("steps", []), start=1)
    ]


def task_track(task: dict) -> str:
    return str(task.get("track") or "required")


def record_task_id(record: dict) -> str:
    return str(record.get("task_id") or record.get("v7_task_ref") or "")


def record_outcome(record: dict) -> str:
    value = record.get("outcome")
    return value if value in OUTCOMES else ""


def records_for_task(records: Iterable[dict], task_id: str) -> list[dict]:
    return [record for record in records if record_task_id(record) == task_id]


def completed_checkpoint_ids(records: Iterable[dict], task_id: str) -> set[str]:
    from study_trace.storage import (
        CONFIRMED_CLOSEOUT_AUTHORITY,
        record_authority,
    )

    completed: set[str] = set()
    for record in records_for_task(records, task_id):
        if record.get("completion_revoked"):
            continue
        if record_authority(record) != CONFIRMED_CLOSEOUT_AUTHORITY:
            continue
        results = record.get("checkpoint_results")
        if isinstance(results, dict):
            completed.update(
                str(checkpoint_id)
                for checkpoint_id, result in results.items()
                if result == "done"
            )
    return completed


def checkpoint_state(task: dict, records: Iterable[dict]) -> dict:
    """Project the authoritative checkpoint cursor for one task."""
    from study_trace.audit_events import effective_records

    actual_records = effective_records(records)
    task_id = str(task["id"])
    checkpoint_ids = [str(item["id"]) for item in task_checkpoints(task)]
    completed = completed_checkpoint_ids(actual_records, task_id)
    completed_in_order = [item for item in checkpoint_ids if item in completed]
    current = next((item for item in checkpoint_ids if item not in completed), "")
    return {
        "task_id": task_id,
        "checkpoint_ids": checkpoint_ids,
        "completed_checkpoint_ids": completed_in_order,
        "current_checkpoint_id": current,
        "complete": task_is_done(task, actual_records),
    }


def checkpoint_transition(
    task: dict,
    records: Iterable[dict],
    checkpoint_id: str,
    outcome: str,
) -> dict:
    """Validate and project one checkpoint result without mutating records."""
    state = checkpoint_state(task, records)
    if checkpoint_id not in state["checkpoint_ids"]:
        raise ValueError("草稿检查点不属于当前任务")
    current = state["current_checkpoint_id"]
    if checkpoint_id != current:
        raise ValueError(
            f"草稿检查点不是当前检查点: {checkpoint_id or '-'} != {current or '-'}"
        )
    checkpoint_result = "done" if outcome == "done" else outcome
    completed_after = set(state["completed_checkpoint_ids"])
    if checkpoint_result == "done":
        completed_after.add(checkpoint_id)
    next_checkpoint = next(
        (item for item in state["checkpoint_ids"] if item not in completed_after), ""
    )
    return {
        "checkpoint_result": checkpoint_result,
        "next_checkpoint_id": next_checkpoint,
        "effective_outcome": (
            "partial" if outcome == "done" and next_checkpoint else outcome
        ),
    }


def task_is_done(task: dict, records: Iterable[dict]) -> bool:
    from study_trace.storage import (
        CONFIRMED_CLOSEOUT_AUTHORITY,
        record_authority,
    )

    from study_trace.audit_events import effective_records

    task_records = records_for_task(effective_records(records), task["id"])
    confirmed_records = [
        record
        for record in task_records
        if record_authority(record) == CONFIRMED_CLOSEOUT_AUTHORITY
    ]
    required = {item["id"] for item in task_checkpoints(task)}
    completed = completed_checkpoint_ids(confirmed_records, task["id"])
    return bool(required) and required.issubset(completed) and any(
        record_outcome(record) == "done" for record in confirmed_records
    )


def select_current(
    tasks: list[dict],
    records: list[dict],
    *,
    task_override: str | None = None,
    track: str = "required",
) -> dict:
    if task_override and not any(task.get("id") == task_override for task in tasks):
        raise ValueError(f"未知任务 id: {task_override}")
    from study_trace.audit_events import effective_records

    records = effective_records(records)
    candidates = [task for task in tasks if task_track(task) == track]

    task = next((item for item in candidates if not task_is_done(item, records)), None)
    if task is None:
        return {"complete": True, "track": track, "task": None, "checkpoint": None}
    if task_override and task.get("id") != task_override:
        raise ValueError(
            f"不能跳过当前任务 {task.get('id')}；指定任务必须等于权威游标"
        )

    checkpoints = task_checkpoints(task)
    completed = completed_checkpoint_ids(records, task["id"])
    checkpoint = next((item for item in checkpoints if item["id"] not in completed), None)
    if checkpoint is None:
        checkpoint = checkpoints[-1] if checkpoints else None
    return {
        "complete": False,
        "track": task_track(task),
        "task": task,
        "checkpoint": checkpoint,
        "completed_checkpoints": sorted(completed),
        "checkpoint_count": len(checkpoints),
    }


def progress_summary(tasks: list[dict], records: list[dict]) -> dict:
    from study_trace.audit_events import effective_records

    records = effective_records(records)
    result: dict[str, dict] = {}
    for track in ("required", "enhancement"):
        track_tasks = [task for task in tasks if task_track(task) == track]
        done = sum(task_is_done(task, records) for task in track_tasks)
        result[track] = {
            "done": done,
            "total": len(track_tasks),
            "complete": bool(track_tasks) and done == len(track_tasks),
        }
    return result


def track_progress(tasks: list[dict], records: list[dict], *, track: str) -> dict:
    """Project task and checkpoint totals for one execution track."""
    from study_trace.audit_events import effective_records

    records = effective_records(records)
    track_tasks = [task for task in tasks if task_track(task) == track]
    tasks_done = sum(task_is_done(task, records) for task in track_tasks)
    checkpoints_total = 0
    checkpoints_done = 0
    for task in track_tasks:
        state = checkpoint_state(task, records)
        checkpoints_total += len(state["checkpoint_ids"])
        checkpoints_done += len(state["completed_checkpoint_ids"])
    return {
        "tasks_done": tasks_done,
        "tasks_total": len(track_tasks),
        "checkpoints_done": checkpoints_done,
        "checkpoints_total": checkpoints_total,
        "complete": bool(track_tasks) and tasks_done == len(track_tasks),
    }


def catalog_state(
    tasks: list[dict],
    records: list[dict],
    *,
    task_override: str | None = None,
    track: str = "required",
) -> dict:
    """Return the shared cursor and progress projection for a task catalog."""
    return {
        "cursor": select_current(
            tasks, records, task_override=task_override, track=track
        ),
        "progress": progress_summary(tasks, records),
        "track_progress": track_progress(tasks, records, track=track),
    }
