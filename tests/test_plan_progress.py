"""Tests for plan_progress module."""
import json
import pytest
from pathlib import Path
from unittest.mock import patch

from study_trace import plan_progress as pp, storage


def _make_plan_with_phases():
    """Create a minimal plan with test phases."""
    return {
        "plan_version": "v7",
        "name": "Test Plan",
        "start_date": "2026-07-01",
        "updated_at": "2026-07-01 00:00:00",
        "current_phase": 1,
        "current_week": 1,
        "phases": [
            {
                "id": 1, "name": "Phase One", "status": "in_progress",
                "checklist": [
                    {"text": "Task A", "done": False},
                    {"text": "Task B", "done": False},
                ],
                "exit_criteria": ["criteria 1"],
            },
            {
                "id": 2, "name": "Phase Two", "status": "not_started",
                "checklist": [
                    {"text": "Task C", "done": False},
                ],
                "exit_criteria": ["criteria 2"],
            },
            {
                "id": 5, "name": "Phase Five", "status": "not_started",
                "checklist": [
                    {"text": "Task D", "done": False},
                ],
                "exit_criteria": ["criteria 5"],
            },
        ],
        "weekly_load": {
            "1": {"label": "Week 1", "min_blocks": 8, "max_blocks": 12, "target_hours": "12~18"}
        },
        "daily_load_levels": {},
        "milestones": [],
    }


@pytest.fixture
def temp_plan_dir(tmp_path: Path):
    """Redirect plan file to temp directory."""
    old_data = pp.DATA_DIR
    old_plan = pp.PLAN_FILE
    pp.DATA_DIR = tmp_path / "data"
    pp.PLAN_FILE = pp.DATA_DIR / "plan_v7.json"
    yield tmp_path
    pp.DATA_DIR = old_data
    pp.PLAN_FILE = old_plan


def test_save_and_load_roundtrip(temp_plan_dir):
    """Save then load preserves data."""
    plan = _make_plan_with_phases()
    pp.save_plan(plan)
    loaded = pp.load_plan()
    assert loaded["current_week"] == 1
    assert len(loaded["phases"]) == 3


def test_save_creates_backup(temp_plan_dir):
    """save_plan creates .bak backup."""
    plan = _make_plan_with_phases()
    pp.save_plan(plan)
    bak = pp.PLAN_FILE.with_suffix(".json.bak")
    assert bak.exists()


def test_reading_a_missing_plan_does_not_create_one():
    assert not pp.PLAN_FILE.exists()

    progress = pp.get_plan_progress()

    assert progress["plan_version"] == "v7"
    assert pp.get_report_section() == ""
    assert not pp.PLAN_FILE.exists()


def test_global_test_isolation_redirects_plan_file_to_test_data_dir():
    assert pp.PLAN_FILE == storage.get_data_dir() / "plan_v7.json"


def test_update_checklist(temp_plan_dir):
    """update_checklist toggles item done state."""
    pp.save_plan(_make_plan_with_phases())
    assert pp.update_checklist(phase_id=1, item_index=0, done=True)
    loaded = pp.load_plan()
    phase1 = [p for p in loaded["phases"] if p["id"] == 1][0]
    assert phase1["checklist"][0]["done"] is True
    assert "done_at" in phase1["checklist"][0]


def test_complete_phase_marks_all_checklist_done(temp_plan_dir):
    """complete_phase sets all checklist items to done (100% invariant)."""
    pp.save_plan(_make_plan_with_phases())
    pp.complete_phase(1)
    plan = pp.load_plan()
    phase1 = [p for p in plan["phases"] if p["id"] == 1][0]
    assert phase1["status"] == "completed"
    assert phase1.get("completed_at") is not None
    for item in phase1["checklist"]:
        assert item["done"] is True


def test_complete_phase_advances_non_consecutive_ids(temp_plan_dir):
    """complete_phase advances to next phase even with non-consecutive IDs (1->2 skips 5)."""
    pp.save_plan(_make_plan_with_phases())
    pp.complete_phase(1)
    loaded = pp.load_plan()
    assert loaded["current_phase"] == 2
    new_current = [p for p in loaded["phases"] if p["id"] == loaded["current_phase"]][0]
    assert new_current["status"] == "in_progress"


def test_get_plan_progress_searches_by_id(temp_plan_dir):
    """get_plan_progress finds phase by ID not index."""
    plan = _make_plan_with_phases()
    plan["current_phase"] = 5  # ID 5, not index 5
    pp.save_plan(plan)
    progress = pp.get_plan_progress()
    cp = progress["current_phase"]
    assert cp is not None
    assert cp["id"] == 5


def test_set_current_week(temp_plan_dir):
    """set_current_week updates week."""
    pp.save_plan(_make_plan_with_phases())
    pp.set_current_week(5)
    plan = pp.load_plan()
    assert plan["current_week"] == 5


@pytest.mark.parametrize("week", [0, -1, 1.5, "2", True, None])
def test_set_current_week_rejects_invalid_values_without_writing(temp_plan_dir, week):
    pp.save_plan(_make_plan_with_phases())
    before = pp.PLAN_FILE.read_text(encoding="utf-8")

    assert pp.set_current_week(week) is False

    assert pp.PLAN_FILE.read_text(encoding="utf-8") == before


def test_update_phase_status_rejects_invalid_status_without_writing(temp_plan_dir):
    pp.save_plan(_make_plan_with_phases())
    before = pp.PLAN_FILE.read_text(encoding="utf-8")

    assert pp.update_phase_status(1, "invalid") is False

    assert pp.PLAN_FILE.read_text(encoding="utf-8") == before


def test_advance_week(temp_plan_dir):
    """advance_week increments week by 1."""
    pp.save_plan(_make_plan_with_phases())
    pp.set_current_week(2)
    pp.advance_week()
    plan = pp.load_plan()
    assert plan["current_week"] == 3
