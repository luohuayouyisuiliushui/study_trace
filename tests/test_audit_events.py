from __future__ import annotations

import pytest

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
    with pytest.raises(AuditEventError, match="已经撤销"):
        append_revocation(record, "again", records=[record, event])


def test_revocation_of_approved_phase_requires_reapproval(monkeypatch):
    record = _closeout()
    monkeypatch.setattr("study_trace.audit_events.phase_for_task", lambda _task_id: 2)
    event = append_revocation(record, "recheck", records=[record], approved_phases={2})
    projected = effective_records([record, event])
    assert projected[0]["reapproval_required"] is True
