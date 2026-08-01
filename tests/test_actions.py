import datetime as dt

from study_trace import actions


def _task() -> dict:
    return {
        "id": "phase2-t0-01",
        "revision": 2,
        "execution_model": "task-capability-v1",
        "track": "required",
        "title": "create/join 最小生命周期",
        "goal": "独立创建线程并 join",
        "entry_policy": "quick-revalidation-v1",
        "capability_gate": {
            "practice_challenge": "独立重写最小 create/join 程序并运行三次。",
            "focus_step_id": "phase2-t0-01-cp04",
        },
        "checkpoints": [
            {
                "id": "phase2-t0-01-cp04",
                "title": "严格编译并运行三次",
                "action": "运行旧成果后独立重写",
            }
        ],
    }


def _state() -> dict:
    return {
        "task_id": "phase2-t0-01",
        "execution_model": "task-capability-v1",
        "track": "required",
        "theory_state": "not_passed",
        "practice_state": "unverified",
        "review_state": "none",
        "artifact_state": "unknown",
        "complete": False,
    }


def test_scheduler_returns_one_capability_action_with_stable_identity():
    action = actions.select_action(
        {"tasks": [_task()]},
        [_state()],
        review_queue=[],
        readiness="normal",
        stop_at=None,
        today=dt.date(2026, 8, 1),
    )

    assert action["kind"] == "task"
    assert action["action_id"] == "task:phase2-t0-01:r2:capability-gate"
    assert action["focus_step"]["id"] == "phase2-t0-01-cp04"
    assert action["current_action"] == "独立重写最小 create/join 程序并运行三次。"
    assert action["theory_state"] == "not_passed"
    assert action["practice_state"] == "unverified"
    assert "checkpoint_position" not in action


def test_due_reinforcement_has_priority_over_the_task_action():
    reinforcement = {
        "id": "reinforcement:record-1:practice:0",
        "kind": "reinforcement",
        "task_id": "phase2-t0-01",
        "dimension": "practice",
        "current_action": "重新独立完成实践验证",
        "processed_today": False,
    }

    action = actions.select_action(
        {"tasks": [_task()]},
        [_state()],
        review_queue=[reinforcement],
        readiness="normal",
        stop_at=None,
        today=dt.date(2026, 8, 1),
    )

    assert action["action_id"] == reinforcement["id"]
    assert action["kind"] == "reinforcement"


def test_processed_review_does_not_consume_the_only_visible_action():
    review = {
        "id": "review:record-1:theory:0",
        "kind": "review",
        "task_id": "phase2-t0-01",
        "dimension": "theory",
        "current_action": "闭卷复述线程生命周期",
        "processed_today": True,
    }

    action = actions.select_action(
        {"tasks": [_task()]},
        [_state()],
        review_queue=[review],
        readiness="normal",
        stop_at=None,
        today=dt.date(2026, 8, 1),
    )

    assert action["kind"] == "task"


def test_stop_boundary_keeps_current_identity_but_blocks_new_work():
    action = actions.select_action(
        {"tasks": [_task()]},
        [_state()],
        review_queue=[],
        readiness="normal",
        stop_at="22:10",
        today=dt.date(2026, 8, 1),
        now=dt.datetime(2026, 8, 1, 22, 10),
    )

    assert action["action_id"] == "task:phase2-t0-01:r2:capability-gate"
    assert action["stop_boundary_reached"] is True
    assert action["new_action_blocked"] is True
    assert action["current_action"] == "停止计时并收尾当前动作。"
