from __future__ import annotations

from pathlib import Path

import pytest

from study_trace import closeout, closeout_lifecycle, task_evidence


def test_lifecycle_merges_and_confirms_legacy_draft(monkeypatch, tmp_path: Path):
    captured = {}

    def fake_confirm(draft, card, **kwargs):
        captured["draft"] = draft
        captured["card"] = card
        captured["kwargs"] = kwargs
        return {"record": {"record_id": "record-1"}, "draft": draft, "joplin": {}}

    monkeypatch.setattr(closeout, "confirm_closeout", fake_confirm)
    card = {
        "id": "task-1",
        "task": {"id": "task-1"},
        "current_checkpoint": {"id": "cp-1"},
        "action_id": "checkpoint:task-1:cp-1",
    }
    draft = {
        "task_id": "task-1",
        "checkpoint_id": "cp-1",
        "action_id": "checkpoint:task-1:cp-1",
        "outcome": "partial",
        "evidence": ["draft.txt"],
    }

    closeout_lifecycle.confirm_closeout_draft(
        draft,
        card,
        {"confirmed": True, "outcome_summary": "done", "support_level": None},
        confirmed=True,
        work_root=tmp_path,
        current_evidence=["green.txt"],
    )

    assert captured["draft"]["outcome_summary"] == "done"
    assert captured["draft"]["evidence"] == ["green.txt"]
    assert "confirmed" not in captured["draft"]
    assert captured["kwargs"]["work_root"] == tmp_path


def test_lifecycle_rejects_fields_outside_execution_model_allowlist(tmp_path: Path):
    card = {
        "id": "task-1",
        "catalog_revision": "rev-1",
        "execution_model": task_evidence.CAPABILITY_MODEL,
        "action_id": "task:task-1:r2:capability-gate",
        "task": {
            "id": "task-1",
            "revision": 2,
            "execution_model": task_evidence.CAPABILITY_MODEL,
        },
    }
    draft = {
        "schema_version": 2,
        "task_id": "task-1",
        "task_revision": 2,
        "catalog_revision": "rev-1",
        "execution_model": task_evidence.CAPABILITY_MODEL,
        "action_id": "task:task-1:r2:capability-gate",
    }

    with pytest.raises(closeout.CloseoutError, match="不允许字段"):
        closeout_lifecycle.confirm_closeout_draft(
            draft,
            card,
            {"confirmed": True, "outcome": "done"},
            confirmed=True,
            work_root=tmp_path,
        )


def test_lifecycle_projects_corrections_and_revocations_together():
    base = {
        "type": "study",
        "record_id": "closeout-1",
        "date": "2026-08-01",
        "authority": "confirmed_closeout_v1",
        "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "checkpoint_results": {"phase2-t0-01-cp01": "done"},
        "duration_hours": 0.5,
        "duration_source": "study_trace_timer",
        "outcome": "done",
        "outcome_summary": "before",
        "content": "done",
        "category": "coding",
        "blocks": [],
        "evidence": ["evidence/run.txt"],
    }
    correction = closeout_lifecycle.append_correction(
        base,
        {"outcome_summary": "after"},
        "clarify",
        records=[base],
    )
    revocation = closeout_lifecycle.append_revocation(
        base,
        "redo",
        records=[base, correction],
        approved_phases={2},
    )

    projected = closeout_lifecycle.effective_records([base, correction, revocation])

    assert projected[0]["outcome_summary"] == "after"
    assert projected[0]["completion_revoked"] is True
    assert projected[0]["reapproval_required"] is True


def test_application_adapters_do_not_reimplement_lifecycle_rules():
    root = Path(__file__).resolve().parents[1]
    closeout_service = (root / "study_trace/application/closeout.py").read_text(
        encoding="utf-8"
    )
    records_service = (root / "study_trace/application/records.py").read_text(
        encoding="utf-8"
    )

    assert "confirm_closeout_draft" in closeout_service
    assert "当前执行模型不允许字段" not in closeout_service
    assert "from study_trace.audit_events import" not in records_service
    assert "closeout_lifecycle.append_revocation" in records_service
