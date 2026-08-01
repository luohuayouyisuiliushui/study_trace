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
    old_source = pp.PLAN_DIR
    pp.DATA_DIR = tmp_path / "data"
    pp.PLAN_FILE = pp.DATA_DIR / "plan_v7.json"
    pp.PLAN_DIR = tmp_path / "plan-source"
    pp.PLAN_DIR.mkdir()
    (pp.PLAN_DIR / "01-phase-one.md").write_text("# 阶段 1：Phase One\n", encoding="utf-8")
    (pp.PLAN_DIR / "02-phase-two.md").write_text("# 阶段 2：Phase Two\n", encoding="utf-8")
    (pp.PLAN_DIR / "05-phase-five.md").write_text("# 阶段 5：Phase Five\n", encoding="utf-8")
    yield tmp_path
    pp.DATA_DIR = old_data
    pp.PLAN_FILE = old_plan
    pp.PLAN_DIR = old_source


def test_save_and_load_roundtrip(temp_plan_dir):
    """Save then load preserves data."""
    plan = _make_plan_with_phases()
    pp.save_plan(plan)
    loaded = pp.load_plan()
    assert loaded["current_week"] == 1
    assert len(loaded["phases"]) == 3


def test_save_persists_only_manual_plan_facts(temp_plan_dir):
    plan = _make_plan_with_phases()
    plan["phase_approvals"] = {"1": "2026-07-29"}
    plan["load_preference"] = "high"

    pp.save_plan(plan)

    persisted = json.loads(pp.PLAN_FILE.read_text(encoding="utf-8"))
    assert set(persisted) == {
        "phase_approvals",
        "phase_approval_history",
        "phase_activations",
        "current_week",
        "load_preference",
    }
    assert persisted == {
        "phase_approvals": {"1": "2026-07-29"},
        "phase_approval_history": {},
        "phase_activations": {},
        "current_week": 1,
        "load_preference": "high",
    }


def test_load_combines_manual_facts_with_markdown_phase_structure(
    temp_plan_dir,
    monkeypatch,
):
    source_dir = temp_plan_dir / "v7"
    _write_plan_source(source_dir)
    monkeypatch.setattr(pp, "PLAN_DIR", source_dir)
    pp.PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
    pp.PLAN_FILE.write_text(
        json.dumps(
            {
                "phase_approvals": {"1": "2026-07-29"},
                "current_week": 4,
                "load_preference": "low",
            }
        ),
        encoding="utf-8",
    )

    loaded = pp.load_plan()

    assert [(phase["id"], phase["name"]) for phase in loaded["phases"]] == [
        (1, "Phase One"),
        (2, "Phase Two"),
        (5, "Phase Five"),
    ]
    assert loaded["phase_approvals"] == {"1": "2026-07-29"}
    assert loaded["current_week"] == 4
    assert loaded["load_preference"] == "low"


def test_save_creates_backup(temp_plan_dir):
    """save_plan creates .bak backup."""
    plan = _make_plan_with_phases()
    pp.save_plan(plan)
    bak = pp.PLAN_FILE.with_suffix(".json.bak")
    assert bak.exists()


def test_backup_keeps_the_previous_plan_version(temp_plan_dir):
    plan = _make_plan_with_phases()
    pp.save_plan(plan)
    previous = pp.PLAN_FILE.read_text(encoding="utf-8")
    plan["current_week"] = 2

    pp.save_plan(plan)

    assert pp.PLAN_FILE.with_suffix(".json.bak").read_text(encoding="utf-8") == previous


def test_reading_a_missing_plan_does_not_create_one():
    assert not pp.PLAN_FILE.exists()

    progress = pp.get_plan_progress()

    assert progress["plan_version"] == "v7"
    assert progress["current_phase"] is not None
    assert pp.get_report_section()
    assert not pp.PLAN_FILE.exists()


def test_global_test_isolation_redirects_plan_file_to_test_data_dir():
    assert pp.PLAN_FILE == storage.get_data_dir() / "plan_v7.json"


def test_phase_two_progress_is_derived_from_confirmed_records(temp_plan_dir):
    pp.save_plan(_make_plan_with_phases())
    catalog = {
        "tasks": [{
            "id": "phase2-t0-01", "track": "required",
            "checkpoints": [{"id": "phase2-t0-01-cp01", "title": "闭环"}],
        }]
    }
    records = [{
        "type": "study", "task_id": "phase2-t0-01", "outcome": "done",
        "authority": "confirmed_closeout_v1", "date": "2026-08-01",
        "checkpoint_results": {"phase2-t0-01-cp01": "done"},
    }]
    plan = pp.load_plan()
    plan["phase_approvals"] = {"1": "2026-07-01"}
    pp.save_plan(plan)

    progress = pp.get_plan_progress(records=records, catalog=catalog)

    assert progress["current_phase"]["id"] == 2
    assert progress["current_phase"]["status"] == "awaiting_approval"
    assert progress["current_phase"]["progress"] == 100
    assert progress["phase_two"]["checkpoints_done"] == 1
    assert progress["weekly_checkpoints"]["done"] == 1


def test_runtime_v4_phase_progress_has_discrete_states_without_weekly_quota(
    temp_plan_dir,
):
    pp.save_plan(_make_plan_with_phases())
    plan = pp.load_plan()
    plan["phase_approvals"] = {"1": "2026-07-01"}
    pp.save_plan(plan)
    catalog = {
        "schema_version": 4,
        "phase_exit_policy": {"active_model": "required-tasks-v1"},
        "review_policy": {
            "dimensions": ["theory", "practice"],
            "pass_intervals_days": [1, 3, 7, 14, 30],
            "failure_action": "reinforcement",
            "daily_priority_limit": 1,
        },
        "tasks": [
            {
                "id": "phase2-t0-01",
                "revision": 2,
                "track": "required",
                "execution_model": "task-capability-v1",
                "checkpoints": [],
            }
        ],
    }
    records = [
        {
            "type": "study",
            "record_id": "attempt-t0-01",
            "record_schema": "task-attempt-v2",
            "authority": "confirmed_closeout_v2",
            "task_id": "phase2-t0-01",
            "task_revision": 2,
            "theory_result": "passed",
            "practice_result": "passed",
            "evidence_level": "independent",
            "outcome": "done",
            "date": "2026-08-01",
        }
    ]

    progress = pp.get_plan_progress(records=records, catalog=catalog)

    assert progress["phase_two"]["tasks"]["phase2-t0-01"] == "independent"
    assert progress["phase_two"]["active_phase_exit_model"] == "required-tasks-v1"
    assert progress["phase_two"]["manual_approval"] is False
    assert progress["phase_two"]["unresolved_reinforcements"] == 0
    assert "weekly_checkpoints" not in progress
    assert progress["current_phase"]["progress"] is None
    summary = pp.format_plan_summary(progress)
    assert "None%" not in summary
    assert "阶段二检查点" not in summary
    assert "阶段二任务" in summary


def test_approve_phase_writes_only_manual_approval(temp_plan_dir):
    pp.save_plan(_make_plan_with_phases())
    before_phases = json.dumps(pp.load_plan()["phases"], ensure_ascii=False, sort_keys=True)
    assert pp.approve_phase(1)
    plan = pp.load_plan()
    assert plan["phase_approvals"]["1"]
    assert json.dumps(plan["phases"], ensure_ascii=False, sort_keys=True) == before_phases


def _completed_phase_two_facts():
    catalog = {
        "tasks": [{
            "id": "phase2-t0-01", "track": "required",
            "checkpoints": [{"id": "phase2-t0-01-cp01", "title": "闭环"}],
        }]
    }
    records = [{
        "type": "study", "task_id": "phase2-t0-01", "outcome": "done",
        "authority": "confirmed_closeout_v1", "date": "2026-08-01",
        "checkpoint_results": {"phase2-t0-01-cp01": "done"},
    }]
    return records, catalog


def test_phase_two_approval_requires_previous_approval_and_completed_required_work(temp_plan_dir):
    pp.save_plan(_make_plan_with_phases())
    records, catalog = _completed_phase_two_facts()

    assert pp.approve_phase(2, records=[], catalog=catalog) is False
    assert pp.approve_phase(2, records=records, catalog=catalog) is False
    assert pp.approve_phase(1) is True
    assert pp.approve_phase(2, records=records, catalog=catalog) is True


def test_revoking_last_approval_does_not_restore_legacy_status(temp_plan_dir):
    plan = _make_plan_with_phases()
    plan["phases"][0]["status"] = "completed"
    pp.save_plan(plan)

    assert pp.approve_phase(1, approved=False)

    loaded = pp.load_plan()
    assert loaded["phase_approvals"] == {}
    assert pp.get_plan_progress(records=[], catalog={"tasks": []})["completed_phases"] == 0


def test_approval_projection_selects_next_unapproved_phase_without_mutating_current_phase(temp_plan_dir):
    pp.save_plan(_make_plan_with_phases())
    pp.approve_phase(1)
    loaded = pp.load_plan()
    assert loaded["current_phase"] == 2
    assert pp.get_plan_progress(records=[], catalog={"tasks": []})["current_phase"]["id"] == 2


def test_get_plan_progress_searches_by_id(temp_plan_dir):
    """get_plan_progress finds phase by ID not index."""
    plan = _make_plan_with_phases()
    plan["phase_approvals"] = {"1": "2026-07-01", "2": "2026-07-02"}
    pp.save_plan(plan)
    progress = pp.get_plan_progress()
    cp = progress["current_phase"]
    assert cp is not None
    assert cp["id"] == 5


def test_job_search_requires_phase_two_approval_and_explicit_phase_six_activation(temp_plan_dir):
    plan = _make_plan_with_phases()
    pp.save_plan(plan)

    assert pp.get_plan_progress()["job_search_active"] is False

    plan["phase_approvals"] = {"2": "2026-07-29"}
    pp.save_plan(plan)
    assert pp.get_plan_progress()["job_search_active"] is False

    assert pp.activate_phase(6) is True
    assert pp.get_plan_progress()["job_search_active"] is True


def test_missing_markdown_source_preserves_manual_approvals_on_unrelated_save(
    temp_plan_dir, monkeypatch
):
    plan = _make_plan_with_phases()
    plan["phase_approvals"] = {"1": "2026-07-29"}
    pp.save_plan(plan)
    monkeypatch.setattr(pp, "PLAN_DIR", temp_plan_dir / "missing-source")

    assert pp.set_load_preference("high") is True

    persisted = json.loads(pp.PLAN_FILE.read_text(encoding="utf-8"))
    assert persisted["phase_approvals"] == {"1": "2026-07-29"}


def _write_plan_source(source_dir: Path, *, phase_two_name: str = "Phase Two"):
    source_dir.mkdir()
    (source_dir / "01-phase-one.md").write_text("# 阶段 1：Phase One\n", encoding="utf-8")
    (source_dir / "02-phase-two.md").write_text(f"# 阶段 2：{phase_two_name}\n", encoding="utf-8")
    (source_dir / "05-phase-five.md").write_text("# 阶段 5：Phase Five\n", encoding="utf-8")


def test_check_plan_mirror_accepts_matching_markdown_without_writing(tmp_path):
    source_dir = tmp_path / "v7"
    _write_plan_source(source_dir)
    plan = _make_plan_with_phases()
    for phase, filename in zip(plan["phases"], ["01-phase-one.md", "02-phase-two.md", "05-phase-five.md"]):
        phase["file"] = filename
    before = json.dumps(plan, ensure_ascii=False, sort_keys=True)

    result = pp.check_plan_mirror(source_dir, plan)

    assert result["ok"] is True
    assert json.dumps(plan, ensure_ascii=False, sort_keys=True) == before


def test_check_plan_mirror_reports_phase_name_drift(tmp_path):
    source_dir = tmp_path / "v7"
    _write_plan_source(source_dir, phase_two_name="Changed Name")
    plan = _make_plan_with_phases()
    for phase, filename in zip(plan["phases"], ["01-phase-one.md", "02-phase-two.md", "05-phase-five.md"]):
        phase["file"] = filename

    result = pp.check_plan_mirror(source_dir, plan)

    assert result["ok"] is False
    name_check = next(check for check in result["checks"] if check["code"] == "phase_name")
    assert name_check["phase_id"] == 2


def test_check_plan_mirror_reports_source_phase_missing_in_mirror(tmp_path):
    source_dir = tmp_path / "v7"
    _write_plan_source(source_dir)
    (source_dir / "03-phase-three.md").write_text("# 阶段 3：Phase Three\n", encoding="utf-8")
    plan = _make_plan_with_phases()
    for phase, filename in zip(plan["phases"], ["01-phase-one.md", "02-phase-two.md", "05-phase-five.md"]):
        phase["file"] = filename

    result = pp.check_plan_mirror(source_dir, plan)

    assert result["ok"] is False
    missing = next(check for check in result["checks"] if check["code"] == "phase_missing_in_mirror")
    assert missing["phase_id"] == 3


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


def test_approve_phase_rejects_invalid_phase_without_writing(temp_plan_dir):
    pp.save_plan(_make_plan_with_phases())
    before = pp.PLAN_FILE.read_text(encoding="utf-8")

    assert pp.approve_phase(99) is False

    assert pp.PLAN_FILE.read_text(encoding="utf-8") == before


def test_set_load_preference(temp_plan_dir):
    pp.save_plan(_make_plan_with_phases())
    assert pp.set_load_preference("high") is True
    assert pp.load_plan()["load_preference"] == "high"
    before = pp.PLAN_FILE.read_text(encoding="utf-8")
    assert pp.set_load_preference("minutes") is False
    assert pp.PLAN_FILE.read_text(encoding="utf-8") == before


def test_advance_week(temp_plan_dir):
    """advance_week increments week by 1."""
    pp.save_plan(_make_plan_with_phases())
    pp.set_current_week(2)
    pp.advance_week()
    plan = pp.load_plan()
    assert plan["current_week"] == 3
