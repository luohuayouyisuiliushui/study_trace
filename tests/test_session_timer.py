import datetime as dt

import pytest

from study_trace import session_timer


UTC = dt.timezone.utc


def test_timer_tracks_only_running_intervals_and_persists():
    start = dt.datetime(2026, 7, 29, 10, 0, tzinfo=UTC)
    running = session_timer.start("phase2-t0-01", "phase2-t0-01-cp01", now=start)
    assert running["state"] == "running"

    paused = session_timer.pause(now=start + dt.timedelta(minutes=20))
    assert paused["elapsed_seconds"] == 1200
    resumed = session_timer.resume(now=start + dt.timedelta(minutes=50))
    assert resumed["elapsed_seconds"] == 1200

    stopped = session_timer.stop(now=start + dt.timedelta(minutes=65))
    assert stopped["state"] == "stopped"
    assert stopped["elapsed_seconds"] == 2100
    idle = session_timer.status(now=start + dt.timedelta(hours=2))
    assert idle["state"] == "idle"
    assert idle["last_session"]["elapsed_seconds"] == 2100


def test_timer_rejects_invalid_transitions_and_stop_time():
    with pytest.raises(session_timer.TimerError, match="运行中的"):
        session_timer.pause()
    with pytest.raises(session_timer.TimerError, match="HH:MM"):
        session_timer.start("task", "checkpoint", stop_at="25:99")

    session_timer.start("task", "checkpoint")
    with pytest.raises(session_timer.TimerError, match="已有"):
        session_timer.start("other", "other-cp")
    with pytest.raises(session_timer.TimerError, match="已暂停"):
        session_timer.resume()


def test_timer_stop_at_is_a_boundary_not_a_duration_estimate():
    result = session_timer.start("task", "checkpoint", stop_at="22:10")
    assert result["stop_at"] == "22:10"
    assert result["elapsed_seconds"] < 1


def test_sessions_started_at_the_same_timestamp_still_have_unique_ids():
    now = dt.datetime(2026, 7, 29, 10, 0, tzinfo=dt.timezone.utc)
    first = session_timer.start("task", "cp01", now=now)
    session_timer.stop(now=now)
    second = session_timer.start("task", "cp02", now=now)

    assert first["session_id"] != second["session_id"]


def test_capability_timer_persists_action_identity_without_checkpoint():
    started = session_timer.start(
        "phase2-t0-01",
        action_id="task:phase2-t0-01:r2:capability-gate",
        execution_model="task-capability-v1",
        focus_step_id="phase2-t0-01-cp04",
    )

    assert started["action_id"] == "task:phase2-t0-01:r2:capability-gate"
    assert started["execution_model"] == "task-capability-v1"
    assert started["focus_step_id"] == "phase2-t0-01-cp04"
    assert "checkpoint_id" not in started

    stopped = session_timer.stop()
    persisted = session_timer.get_stopped_session(stopped["session_id"])
    assert persisted is not None
    assert persisted["action_id"] == started["action_id"]
    assert "checkpoint_id" not in persisted


def test_new_legacy_timer_sessions_gain_a_stable_action_identity():
    started = session_timer.start("task-1", "checkpoint-1")

    assert started["execution_model"] == "checkpoint-closure-v1"
    assert started["action_id"] == "checkpoint:task-1:checkpoint-1"
    assert started["checkpoint_id"] == "checkpoint-1"


def test_capability_timer_requires_action_id():
    with pytest.raises(session_timer.TimerError, match="action_id"):
        session_timer.start("phase2-t0-01", execution_model="task-capability-v1")
