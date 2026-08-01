"""Persistent total-focus session timer.

The timer owns total focused time. study-assistant timing is a non-additive
breakdown and is never merged into the elapsed value stored here.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path

from study_trace import storage


class TimerError(RuntimeError):
    """The requested timer transition is not valid."""


LEGACY_MODEL = "checkpoint-closure-v1"
CAPABILITY_MODEL = "task-capability-v1"


def _state_path() -> Path:
    return storage.get_data_dir() / "session_timer.json"


def state_path() -> Path:
    """Return the authoritative timer state path for versioning and diagnostics."""
    return _state_path()


def _now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def _parse(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.astimezone()


def _empty_state() -> dict:
    return {"version": 1, "active": None, "sessions": []}


def load_state() -> dict:
    path = _state_path()
    if not path.exists():
        return _empty_state()
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TimerError(f"无法读取计时器状态: {error}") from error
    if not isinstance(state, dict) or state.get("version") != 1:
        raise TimerError("计时器状态格式无效")
    state.setdefault("active", None)
    state.setdefault("sessions", [])
    return state


def _save(state: dict) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    storage.atomic_write(path, json.dumps(state, ensure_ascii=False, indent=2))


@contextmanager
def _write_lock():
    handle = storage._acquire_write_lock()
    try:
        yield
    finally:
        storage._release_write_lock(handle)


def _elapsed(session: dict, now: dt.datetime) -> float:
    elapsed = float(session.get("elapsed_seconds") or 0)
    if session.get("state") == "running" and session.get("active_started_at"):
        elapsed += max(0.0, (now - _parse(session["active_started_at"])).total_seconds())
    return round(elapsed, 3)


def status(*, now: dt.datetime | None = None) -> dict:
    current = now or _now()
    state = load_state()
    active = state.get("active")
    if active:
        result = dict(active)
        result["elapsed_seconds"] = _elapsed(active, current)
        result["last_session"] = state["sessions"][-1] if state["sessions"] else None
        return result
    return {
        "state": "idle",
        "elapsed_seconds": 0.0,
        "last_session": state["sessions"][-1] if state["sessions"] else None,
    }


def get_stopped_session(session_id: str) -> dict | None:
    """Read one stopped session from persisted timer history."""
    if not session_id:
        return None
    for session in reversed(load_state().get("sessions", [])):
        if (
            isinstance(session, dict)
            and session.get("session_id") == session_id
            and session.get("state") == "stopped"
        ):
            return dict(session)
    return None


def start(
    task_id: str,
    checkpoint_id: str | None = None,
    *,
    action_id: str | None = None,
    execution_model: str = LEGACY_MODEL,
    focus_step_id: str | None = None,
    stop_at: str | None = None,
    now: dt.datetime | None = None,
) -> dict:
    if not task_id:
        raise TimerError("启动计时需要 task_id")
    if execution_model == LEGACY_MODEL:
        if not checkpoint_id:
            raise TimerError("旧模型启动计时需要 checkpoint_id")
        action_id = action_id or f"checkpoint:{task_id}:{checkpoint_id}"
    elif execution_model == CAPABILITY_MODEL:
        if checkpoint_id:
            raise TimerError("任务能力模型不能绑定 checkpoint_id")
        if not action_id:
            raise TimerError("任务能力模型启动计时需要 action_id")
    else:
        raise TimerError(f"不支持的执行模型: {execution_model}")
    if stop_at and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", stop_at):
        raise TimerError("stop_at 必须是 HH:MM")
    current = now or _now()
    with _write_lock():
        state = load_state()
        if state.get("active"):
            raise TimerError("已有运行中或已暂停的学习会话")
        session = {
            "session_id": str(uuid.uuid4()),
            "task_id": task_id,
            "action_id": action_id,
            "execution_model": execution_model,
            "state": "running",
            "started_at": current.isoformat(),
            "active_started_at": current.isoformat(),
            "elapsed_seconds": 0.0,
            "stop_at": stop_at,
            "pause_count": 0,
        }
        if checkpoint_id:
            session["checkpoint_id"] = checkpoint_id
        if focus_step_id:
            session["focus_step_id"] = focus_step_id
        state["active"] = session
        _save(state)
        return status(now=current)


def pause(*, now: dt.datetime | None = None) -> dict:
    current = now or _now()
    with _write_lock():
        state = load_state()
        session = state.get("active")
        if not session or session.get("state") != "running":
            raise TimerError("只有运行中的计时器可以暂停")
        session["elapsed_seconds"] = _elapsed(session, current)
        session["active_started_at"] = None
        session["state"] = "paused"
        session["paused_at"] = current.isoformat()
        session["pause_count"] = int(session.get("pause_count") or 0) + 1
        _save(state)
        return status(now=current)


def resume(*, now: dt.datetime | None = None) -> dict:
    current = now or _now()
    with _write_lock():
        state = load_state()
        session = state.get("active")
        if not session or session.get("state") != "paused":
            raise TimerError("只有已暂停的计时器可以继续")
        session["state"] = "running"
        session["active_started_at"] = current.isoformat()
        session["resumed_at"] = current.isoformat()
        _save(state)
        return status(now=current)


def stop(*, now: dt.datetime | None = None) -> dict:
    current = now or _now()
    with _write_lock():
        state = load_state()
        session = state.get("active")
        if not session:
            raise TimerError("当前没有可结束的学习会话")
        session["elapsed_seconds"] = _elapsed(session, current)
        session["active_started_at"] = None
        session["state"] = "stopped"
        session["ended_at"] = current.isoformat()
        state["sessions"].append(session)
        state["sessions"] = state["sessions"][-200:]
        state["active"] = None
        _save(state)
        return dict(session)
