from __future__ import annotations


def test_start_current_timer_derives_task_and_checkpoint(monkeypatch):
    from study_trace.application import timer

    plan = {
        "state": "ready",
        "cards": [
            {
                "id": "phase2-t0-01",
                "current_checkpoint": {"id": "phase2-t0-01-cp01"},
            }
        ],
    }
    captured = {}
    expected = {"state": "running", "session_id": "session-1"}

    monkeypatch.setattr(timer, "get_daily_plan", lambda **kwargs: plan)

    def fake_start(
        task_id,
        checkpoint_id,
        *,
        action_id=None,
        execution_model=None,
        focus_step_id=None,
        stop_at=None,
    ):
        captured.update(
            task_id=task_id,
            checkpoint_id=checkpoint_id,
            action_id=action_id,
            execution_model=execution_model,
            focus_step_id=focus_step_id,
            stop_at=stop_at,
        )
        return expected

    monkeypatch.setattr(timer.session_timer, "start", fake_start)

    result = timer.start_current_timer(
        stop_at="22:10",
        track="required",
        catalog_path="catalog.json",
    )

    assert result is expected
    assert captured == {
        "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "action_id": "checkpoint:phase2-t0-01:phase2-t0-01-cp01",
        "execution_model": "checkpoint-closure-v1",
        "focus_step_id": "phase2-t0-01-cp01",
        "stop_at": "22:10",
    }


def test_start_current_timer_forwards_plan_inputs(monkeypatch):
    from study_trace.application import timer

    captured = {}
    plan = {
        "state": "ready",
        "cards": [{"id": "task-1", "current_checkpoint": {"id": "cp-1"}}],
    }

    def fake_plan(**kwargs):
        captured.update(kwargs)
        return plan

    monkeypatch.setattr(timer, "get_daily_plan", fake_plan)
    monkeypatch.setattr(timer.session_timer, "start", lambda *_args, **_kwargs: {})

    timer.start_current_timer(
        stop_at="21:30",
        date="2026-08-01",
        readiness="low",
        track="enhancement",
        catalog_path="catalog.json",
        records=[],
        assistant_plan={"id": "assistant"},
        work_root="work",
    )

    assert captured == {
        "stop_at": "21:30",
        "date": "2026-08-01",
        "readiness": "low",
        "track": "enhancement",
        "catalog_path": "catalog.json",
        "records": [],
        "assistant_plan": {"id": "assistant"},
        "work_root": "work",
    }


def test_timer_actions_delegate_to_persistent_timer(monkeypatch):
    from study_trace.application import timer

    monkeypatch.setattr(timer.session_timer, "pause", lambda: {"state": "paused"})
    monkeypatch.setattr(timer.session_timer, "resume", lambda: {"state": "running"})
    monkeypatch.setattr(timer.session_timer, "stop", lambda: {"state": "stopped"})
    monkeypatch.setattr(timer.session_timer, "status", lambda: {"state": "idle"})

    assert timer.pause_timer() == {"state": "paused"}
    assert timer.resume_timer() == {"state": "running"}
    assert timer.stop_timer() == {"state": "stopped"}
    assert timer.get_timer_status() == {"state": "idle"}


def test_start_current_timer_derives_capability_action_identity(monkeypatch):
    from study_trace.application import timer

    plan = {
        "state": "ready",
        "cards": [
            {
                "id": "phase2-t0-01",
                "task_id": "phase2-t0-01",
                "action_id": "task:phase2-t0-01:r2:capability-gate",
                "execution_model": "task-capability-v1",
                "focus_step": {"id": "phase2-t0-01-cp04"},
            }
        ],
    }
    captured = {}

    monkeypatch.setattr(timer, "get_daily_plan", lambda **_kwargs: plan)

    def fake_start(task_id, checkpoint_id=None, **kwargs):
        captured.update(task_id=task_id, checkpoint_id=checkpoint_id, **kwargs)
        return {"state": "running"}

    monkeypatch.setattr(timer.session_timer, "start", fake_start)

    timer.start_current_timer(
        expected_action="task:phase2-t0-01:r2:capability-gate"
    )

    assert captured == {
        "task_id": "phase2-t0-01",
        "checkpoint_id": None,
        "action_id": "task:phase2-t0-01:r2:capability-gate",
        "execution_model": "task-capability-v1",
        "focus_step_id": "phase2-t0-01-cp04",
        "stop_at": None,
    }


def test_application_rejects_stale_expected_action(monkeypatch):
    import pytest

    from study_trace import session_timer
    from study_trace.application import timer

    monkeypatch.setattr(
        timer,
        "get_daily_plan",
        lambda **_kwargs: {
            "state": "ready",
            "cards": [
                {
                    "id": "phase2-t0-01",
                    "task_id": "phase2-t0-01",
                    "action_id": "task:phase2-t0-01:r2:capability-gate",
                    "execution_model": "task-capability-v1",
                    "focus_step": {"id": "phase2-t0-01-cp04"},
                }
            ],
        },
    )

    with pytest.raises(session_timer.TimerError, match="当前动作"):
        timer.start_current_timer(expected_action="stale-action")


def test_application_rejects_new_timer_after_stop_boundary(monkeypatch):
    import pytest

    from study_trace import session_timer
    from study_trace.application import timer

    monkeypatch.setattr(
        timer,
        "get_daily_plan",
        lambda **_kwargs: {
            "state": "ready",
            "stop_boundary_reached": True,
            "cards": [
                {
                    "id": "phase2-t0-01",
                    "task_id": "phase2-t0-01",
                    "action_id": "task:phase2-t0-01:r2:capability-gate",
                    "execution_model": "task-capability-v1",
                    "focus_step": {"id": "phase2-t0-01-cp04"},
                    "new_action_blocked": True,
                }
            ],
        },
    )
    monkeypatch.setattr(
        timer.session_timer,
        "start",
        lambda *_args, **_kwargs: pytest.fail("blocked timer must not start"),
    )

    with pytest.raises(session_timer.TimerError, match="停止扩展"):
        timer.start_current_timer(stop_at="22:10")
