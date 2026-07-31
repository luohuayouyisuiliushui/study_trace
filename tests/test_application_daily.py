from __future__ import annotations

import pytest

from study_trace.daily_plan import DailyPlanError


def test_get_daily_plan_delegates_structured_inputs(monkeypatch):
    from study_trace.application import daily

    captured = {}
    expected = {"state": "ready", "cards": []}

    def fake_build_daily_plan(**kwargs):
        captured.update(kwargs)
        return expected

    monkeypatch.setattr(daily, "build_daily_plan", fake_build_daily_plan)

    result = daily.get_daily_plan(
        date="2026-08-01",
        readiness="high",
        stop_at="22:10",
        track="enhancement",
        task_override="phase2-c-01",
        catalog_path="catalog.json",
        records=[],
        assistant_plan={"id": "assistant-plan"},
        work_root="work",
    )

    assert result is expected
    assert captured == {
        "date": "2026-08-01",
        "readiness": "high",
        "stop_at": "22:10",
        "track": "enhancement",
        "task_override": "phase2-c-01",
        "catalog_path": "catalog.json",
        "records": [],
        "assistant_plan": {"id": "assistant-plan"},
        "work_root": "work",
    }


def test_require_current_card_returns_only_first_card():
    from study_trace.application.daily import require_current_card

    first = {"id": "task-1"}
    second = {"id": "task-2"}

    assert require_current_card({"state": "ready", "cards": [first, second]}) is first


@pytest.mark.parametrize(
    "plan",
    [
        {"state": "ready", "cards": []},
        {"state": "phase_complete_pending_review", "cards": [], "message": "等待人工确认"},
    ],
)
def test_require_current_card_rejects_non_executable_plan(plan):
    from study_trace.application.daily import require_current_card

    with pytest.raises(DailyPlanError):
        require_current_card(plan)
