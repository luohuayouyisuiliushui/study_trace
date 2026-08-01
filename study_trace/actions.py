"""Select exactly one normalized study action from projected local facts."""

from __future__ import annotations

import datetime as dt


LEGACY_MODEL = "checkpoint-closure-v1"
CAPABILITY_MODEL = "task-capability-v1"
STOP_AT_ACTION = "停止计时并收尾当前动作。"


def _stop_boundary_reached(
    stop_at: str | None,
    today: dt.date,
    now: dt.datetime | None,
) -> bool:
    if not stop_at:
        return False
    current = now or dt.datetime.now().astimezone()
    if current.date() != today:
        return False
    hour, minute = (int(part) for part in stop_at.split(":", 1))
    return (current.hour, current.minute) >= (hour, minute)


def _apply_stop_boundary(action: dict, reached: bool) -> dict:
    if not reached:
        return action
    return {
        **action,
        "current_action": STOP_AT_ACTION,
        "stop_boundary_reached": True,
        "new_action_blocked": True,
    }


def _task_by_id(catalog: dict) -> dict[str, dict]:
    return {
        str(task["id"]): task
        for task in catalog.get("tasks", [])
        if isinstance(task, dict) and task.get("id")
    }


def _review_action(item: dict, task: dict | None, state: dict | None) -> dict:
    task = task if isinstance(task, dict) else {}
    state = state if isinstance(state, dict) else {}
    focus_id = str(item.get("focus_step_id") or item.get("checkpoint_id") or "")
    checkpoints = [
        checkpoint
        for checkpoint in task.get("checkpoints", [])
        if isinstance(checkpoint, dict)
    ]
    focus_step = next(
        (checkpoint for checkpoint in checkpoints if str(checkpoint.get("id") or "") == focus_id),
        None,
    )
    dimension = str(item.get("dimension") or "")
    default_action = (
        "闭卷复述并纠正当前任务的理论要点。"
        if dimension == "theory"
        else "独立重做当前任务的实践验证并保存证据。"
    )
    return {
        **item,
        "action_id": str(item["id"]),
        "task": task,
        "execution_model": str(item.get("execution_model") or task.get("execution_model") or CAPABILITY_MODEL),
        "focus_step": focus_step,
        "current_action": str(item.get("current_action") or default_action),
        "theory_state": str(item.get("theory_state") or state.get("theory_state") or "not_passed"),
        "practice_state": str(item.get("practice_state") or state.get("practice_state") or "unverified"),
        "review_state": "reinforcement" if item.get("kind") == "reinforcement" else "due",
    }


def _capability_action(task: dict, state: dict) -> dict:
    gate = task.get("capability_gate") if isinstance(task.get("capability_gate"), dict) else {}
    checkpoints = [
        item for item in task.get("checkpoints", []) if isinstance(item, dict)
    ]
    focus_id = str(gate.get("focus_step_id") or "")
    focus_step = next(
        (item for item in checkpoints if str(item.get("id") or "") == focus_id),
        None,
    )
    if not focus_id or focus_step is None or not focus_id.startswith(
        f"{task['id']}-cp"
    ):
        raise ValueError(
            f"task-capability-v1 任务 {task['id']} 缺少归属当前任务的 focus_step_id"
        )
    return {
        "kind": "task",
        "action_id": f"task:{task['id']}:r{task['revision']}:capability-gate",
        "task_id": str(task["id"]),
        "execution_model": CAPABILITY_MODEL,
        "focus_step": focus_step,
        "current_action": str(
            gate.get("practice_challenge") or task.get("goal") or task.get("title")
        ),
        "theory_state": state["theory_state"],
        "practice_state": state["practice_state"],
        "review_state": state.get("review_state", "none"),
        "artifact_state": state.get("artifact_state", "unknown"),
        "revalidation_candidate": bool(state.get("revalidation_candidate")),
        "task": task,
    }


def _legacy_action(task: dict, state: dict) -> dict:
    current_id = str(state.get("current_checkpoint_id") or "")
    checkpoint = next(
        (
            item for item in task.get("checkpoints", [])
            if str(item.get("id") or "") == current_id
        ),
        None,
    )
    if checkpoint is None:
        return {}
    return {
        "kind": "task",
        "action_id": f"checkpoint:{task['id']}:{current_id}",
        "task_id": str(task["id"]),
        "execution_model": LEGACY_MODEL,
        "focus_step": checkpoint,
        "current_action": str(checkpoint.get("practice") or checkpoint.get("title") or ""),
        "theory_state": state.get("theory_state", "not_passed"),
        "practice_state": state.get("practice_state", "unverified"),
        "review_state": state.get("review_state", "none"),
        "artifact_state": state.get("artifact_state", "unknown"),
        "task": task,
    }


def select_action(
    catalog: dict,
    task_states: list[dict],
    review_queue: list[dict],
    readiness: str,
    stop_at: str | None,
    today: dt.date,
    *,
    track: str = "required",
    now: dt.datetime | None = None,
) -> dict | None:
    """Return one action; inputs are projections and are never mutated."""
    del readiness
    stop_reached = _stop_boundary_reached(stop_at, today, now)
    due = [
        item
        for item in review_queue
        if isinstance(item, dict) and not item.get("processed_today")
    ]
    tasks = _task_by_id(catalog)
    states = {
        str(state.get("task_id") or ""): state
        for state in task_states
        if isinstance(state, dict)
    }
    if due:
        due.sort(
            key=lambda item: (
                0 if item.get("kind") == "reinforcement" else 1,
                str(item.get("due_date") or ""),
                str(item.get("id") or ""),
            )
        )
        item = due[0]
        return _apply_stop_boundary(
            _review_action(
                item,
                tasks.get(str(item.get("task_id") or "")),
                states.get(str(item.get("task_id") or "")),
            ),
            stop_reached,
        )

    for state in task_states:
        if state.get("complete") or state.get("track", "required") != track:
            continue
        task = tasks.get(str(state.get("task_id") or ""))
        if task is None:
            continue
        if state.get("execution_model") == CAPABILITY_MODEL:
            return _apply_stop_boundary(
                _capability_action(task, state), stop_reached
            )
        action = _legacy_action(task, state)
        if action:
            return _apply_stop_boundary(action, stop_reached)
    return None
