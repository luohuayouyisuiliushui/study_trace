from __future__ import annotations

import pytest

from study_trace import execution, plan_progress
from study_trace.learning_progress import DEFAULT_WEEKLY_TARGET
from study_trace.audit_events import AuditEventError, append_correction, append_revocation, effective_records


def _closeout() -> dict:
    return {
        "type": "study", "record_id": "closeout-1", "date": "2026-08-01",
        "authority": "confirmed_closeout_v1", "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "checkpoint_results": {"phase2-t0-01-cp01": "done"},
        "duration_hours": 0.5, "duration_source": "study_trace_timer",
        "outcome": "done", "outcome_summary": "initial", "evidence": ["evidence/run.txt"],
    }


def test_correction_allowlist_and_timer_duration_is_immutable():
    record = _closeout()
    with pytest.raises(AuditEventError):
        append_correction(record, {"duration_hours": 1}, "wrong", records=[record])
    with pytest.raises(AuditEventError):
        append_correction(record, {"evidence": ["other"]}, "wrong", records=[record])

    event = append_correction(record, {"outcome_summary": "corrected"}, "clarify", records=[record])
    projected = effective_records([record, event])
    assert projected[0]["outcome_summary"] == "corrected"
    assert projected[0]["record_id"] == "closeout-1"


def test_revocation_reopens_checkpoint_and_repeated_revocation_is_rejected():
    record = _closeout()
    event = append_revocation(record, "recheck", records=[record])
    projected = effective_records([record, event])
    assert projected[0]["completion_revoked"] is True
    task = {
        "id": "phase2-t0-01",
        "checkpoints": [{"id": "phase2-t0-01-cp01", "title": "cp1"}],
    }
    assert execution.checkpoint_state(task, [record, event])["current_checkpoint_id"] == (
        "phase2-t0-01-cp01"
    )
    with pytest.raises(AuditEventError, match="已经撤销"):
        append_revocation(record, "again", records=[record, event])


def test_revocation_of_approved_phase_requires_reapproval(monkeypatch):
    record = _closeout()
    monkeypatch.setattr("study_trace.audit_events.phase_for_task", lambda _task_id: 2)
    event = append_revocation(record, "recheck", records=[record], approved_phases={2})
    projected = effective_records([record, event])
    assert projected[0]["reapproval_required"] is True


def test_audit_event_target_must_exist_in_authoritative_records():
    forged = {"type": "study", "record_id": "missing", "content": "forged"}
    with pytest.raises(AuditEventError, match="基础记录"):
        append_correction(forged, {"content": "changed"}, "reason", records=[])


def test_correction_cannot_make_the_effective_record_invalid():
    record = {
        "type": "study",
        "record_id": "ordinary-1",
        "date": "2026-08-01",
        "content": "work",
        "category": "coding",
        "blocks": [],
        "outcome": "partial",
    }
    with pytest.raises(AuditEventError, match="修正后的记录无效"):
        append_correction(record, {"outcome": "invented"}, "reason", records=[record])


def test_recompleted_phase_can_be_manually_reapproved_after_revocation(monkeypatch):
    plan = {
        "phases": [
            {"id": 1, "name": "one", "exit_criteria": []},
            {"id": 2, "name": "two", "exit_criteria": []},
            {"id": 3, "name": "three", "exit_criteria": []},
        ],
        "phase_approvals": {"1": "2026-07-01", "2": "2026-07-31"},
        "phase_approval_history": {},
        "phase_activations": {},
        "current_week": 1,
        "weekly_load": {},
    }
    monkeypatch.setattr(plan_progress, "load_plan", lambda: plan)
    monkeypatch.setattr(plan_progress, "save_plan", lambda value: plan.update(value))
    catalog = {
        "tasks": [
            {
                "id": "phase2-t0-01",
                "track": "required",
                "checkpoints": [
                    {"id": "phase2-t0-01-cp01", "title": "cp1"},
                ],
            }
        ],
        "weekly_target": DEFAULT_WEEKLY_TARGET,
    }
    original = _closeout()
    revoked = append_revocation(
        original,
        "recheck",
        records=[original],
        approved_phases={2},
    )
    assert plan_progress.get_plan_progress(
        records=[revoked, original], catalog=catalog
    )["current_phase"]["status"] == "reapproval_required"

    recompleted = {
        **original,
        "record_id": "closeout-2",
        "session_id": "session-2",
        "created_at": "2026-08-01T06:00:00+08:00",
    }
    records = [recompleted, revoked, original]
    assert plan_progress.approve_phase(
        2,
        records=records,
        catalog=catalog,
    ) is True
    progress = plan_progress.get_plan_progress(records=records, catalog=catalog)
    assert progress["reapproval_required"] is False
    assert progress["phase_approval_history"]["2"] == ["2026-07-31"]


def _closeout_v2() -> dict:
    return {
        "type": "study",
        "record_id": "attempt-t0-01",
        "date": "2026-08-01",
        "record_schema": "task-attempt-v2",
        "authority": "confirmed_closeout_v2",
        "task_id": "phase2-t0-01",
        "task_revision": 2,
        "execution_model": "task-capability-v1",
        "action_id": "task:phase2-t0-01:r2:capability-gate",
        "catalog_revision": "phase2-pilot.1",
        "theory_result": "passed",
        "practice_result": "passed",
        "evidence_level": "independent",
        "generative_help_used": False,
        "evidence_facts": {},
        "outcome": "done",
        "outcome_summary": "initial",
        "evidence": ["evidence/phase2-t0-01.txt"],
    }


def test_v2_correction_uses_the_same_narrow_closeout_allowlist():
    record = _closeout_v2()
    with pytest.raises(AuditEventError, match="不允许"):
        append_correction(record, {"outcome": "partial"}, "wrong", records=[record])
    with pytest.raises(AuditEventError, match="不允许"):
        append_correction(record, {"evidence": ["other"]}, "wrong", records=[record])
    with pytest.raises(AuditEventError, match="不允许"):
        append_correction(record, {"duration_hours": 1}, "wrong", records=[record])

    event = append_correction(
        record, {"outcome_summary": "corrected"}, "clarify", records=[record]
    )
    projected = effective_records([record, event])
    assert projected[0]["outcome_summary"] == "corrected"


def test_v2_closeout_can_be_typed_revoked():
    record = _closeout_v2()
    event = append_revocation(
        record, "recheck", records=[record], approved_phases={2}
    )
    projected = effective_records([record, event])
    assert projected[0]["completion_revoked"] is True
    assert projected[0]["reapproval_required"] is True
    assert event["target_authority"] == "confirmed_closeout_v2"
    state = execution.project_task_state(
        {
            "id": "phase2-t0-01",
            "revision": 2,
            "track": "required",
            "execution_model": "task-capability-v1",
        },
        [record, event],
    )
    assert state["theory_state"] == "not_passed"
    assert state["practice_state"] == "unverified"
    assert state["complete"] is False
