"""Application service for the current-action focus timer."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from study_trace import session_timer
from study_trace.application.daily import get_daily_plan, require_current_card


def start_current_timer(
    *,
    stop_at: str | None = None,
    date: dt.date | str | None = None,
    readiness: str | None = None,
    track: str = "required",
    catalog_path: Path | str | None = None,
    records: list[dict] | None = None,
    assistant_plan: dict | None = None,
    work_root: Path | str | None = None,
    task_override: str | None = None,
    expected_checkpoint: str | None = None,
    expected_action: str | None = None,
) -> dict:
    """Start a timer derived from the server-side current execution card."""
    plan_kwargs = {
        "stop_at": stop_at,
        "date": date,
        "readiness": readiness,
        "track": track,
        "catalog_path": catalog_path,
        "records": records,
        "assistant_plan": assistant_plan,
        "work_root": work_root,
    }
    if task_override is not None:
        plan_kwargs["task_override"] = task_override
    plan = get_daily_plan(
        **plan_kwargs,
    )
    card = require_current_card(plan)
    if plan.get("stop_boundary_reached") or card.get("new_action_blocked"):
        raise session_timer.TimerError(
            "已到停止扩展时间，不能启动新计时；请收尾当前动作"
        )
    execution_model = str(
        card.get("execution_model") or session_timer.LEGACY_MODEL
    )
    task_id = str(card.get("task_id") or card["id"])
    focus_step = card.get("focus_step")
    focus_step_id = (
        str(focus_step.get("id"))
        if isinstance(focus_step, dict) and focus_step.get("id")
        else None
    )
    checkpoint_id = None
    if execution_model == session_timer.LEGACY_MODEL:
        checkpoint = card.get("current_checkpoint")
        if not isinstance(checkpoint, dict) or not checkpoint.get("id"):
            raise session_timer.TimerError("当前动作缺少 checkpoint_id")
        checkpoint_id = str(checkpoint["id"])
        focus_step_id = focus_step_id or checkpoint_id
    action_id = str(card.get("action_id") or "")
    if not action_id and checkpoint_id:
        action_id = f"checkpoint:{task_id}:{checkpoint_id}"
    if not action_id:
        raise session_timer.TimerError("当前动作缺少 action_id")
    if expected_action and expected_action != action_id:
        raise session_timer.TimerError(f"不能跳过当前动作 {action_id}")
    if expected_checkpoint and expected_checkpoint != checkpoint_id:
        raise session_timer.TimerError(
            f"不能跳过当前检查点 {checkpoint_id or '-'}"
        )
    return session_timer.start(
        task_id,
        checkpoint_id,
        action_id=action_id,
        execution_model=execution_model,
        focus_step_id=focus_step_id,
        stop_at=stop_at,
    )


def pause_timer() -> dict:
    return session_timer.pause()


def resume_timer() -> dict:
    return session_timer.resume()


def stop_timer() -> dict:
    return session_timer.stop()


def get_timer_status() -> dict:
    return session_timer.status()
