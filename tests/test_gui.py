"""Dashboard helpers that do not require a Tk display."""

import datetime as dt
from pathlib import Path

from study_trace.dashboard import (
    Dashboard,
    format_elapsed,
    format_action_status,
    format_next_review,
    format_weekly_checkpoint_progress,
    stop_boundary_reached,
)


def test_launchers_import_the_dashboard_owner_directly():
    root = Path(__file__).resolve().parents[1]
    assert not (root / "study_trace" / "gui.py").exists()
    for relative in ("run.py", "study_trace/__main__.py"):
        source = (root / relative).read_text(encoding="utf-8")
        assert "from study_trace.dashboard import Dashboard" in source
        assert "study_trace.gui" not in source


def test_timer_display_is_stable_width():
    assert format_elapsed(0) == "00:00:00"
    assert format_elapsed(3661.8) == "01:01:01"


def test_stop_boundary_is_a_clock_time_not_a_duration():
    now = dt.datetime(2026, 7, 29, 22, 10)
    assert stop_boundary_reached("22:10", now)
    assert not stop_boundary_reached("22:11", now)
    assert not stop_boundary_reached(None, now)


def test_weekly_checkpoint_progress_is_compact_and_keeps_non_done_separate():
    text = format_weekly_checkpoint_progress({
        "done": 7,
        "minimum_done": 10,
        "maximum_done": 12,
        "counts": {"done": 7, "partial": 2, "deferred": 1, "blocked": 1},
    })

    assert text == "本周检查点 7/10-12 · partial 2 · deferred 1 · blocked 1"


def test_dashboard_formats_only_the_next_due_review():
    queue = [{
        "kind": "review",
        "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "interval_days": 7,
    }, {
        "kind": "review",
        "task_id": "phase2-t0-02",
        "checkpoint_id": "phase2-t0-02-cp01",
        "interval_days": 30,
    }]

    assert format_next_review(queue) == "待复习 phase2-t0-01-cp01 · 第 7 天"
    assert format_next_review([]) == "当前无到期复习"


def test_dashboard_formats_unified_action_states_without_checkpoint_quota():
    assert format_action_status({
        "kind": "task",
        "action_id": "task:phase2-t0-01:r2:capability-gate",
        "theory_state": "passed",
        "practice_state": "unverified",
        "review_state": "none",
    }) == "当前动作 · 理论 已通过 · 实践 未验证 · 复习 无"
