from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_ai_checkin import _capability_card, _stop_capability_timer
from tests.test_task_evidence import init_capability_repository


GREEN_TEXT = """schema: green-evidence-v1
command: ./verify.sh
exit_code: 0
prediction: join waits for the worker
observation: output order changed
actual_result: three runs exited 0
conclusion: join controls reclamation, not print order
"""


def _card(work_root: Path, *, evidence: str = "evidence/cp01.txt") -> dict:
    task = {
        "id": "phase2-t0-01",
        "title": "最小线程",
        "goal": "验证线程生命周期",
        "workdir": "~/work/lab",
        "outputs": ["main.c", "evidence/cp01.txt", "evidence/cp02.txt"],
        "checkpoints": [
            {
                "id": "phase2-t0-01-cp01",
                "title": "预测",
                "evidence": evidence,
                "evidence_schema": "green-evidence-v1",
            },
            {
                "id": "phase2-t0-01-cp02",
                "title": "运行",
                "evidence": "evidence/cp02.txt",
                "evidence_schema": "green-evidence-v1",
            },
        ],
        "verify_command": "./verify.sh",
    }
    return {
        "id": task["id"],
        "task": task,
        "current_checkpoint": task["checkpoints"][0],
        "workspace_root": str(work_root),
        "theory": [],
        "closure_contract": {
            "requires_theory_gate": True,
            "theory_gate_blocked": False,
        },
    }


def _use_card(monkeypatch, card):
    from study_trace.application import closeout as service

    monkeypatch.setattr(
        service,
        "get_daily_plan",
        lambda **_kwargs: {"state": "ready", "cards": [card]},
    )
    return service


def test_current_evidence_round_trip_and_verification(tmp_path: Path, monkeypatch):
    service = _use_card(monkeypatch, _card(tmp_path))

    missing = service.read_current_evidence()
    assert missing["path"] == str(tmp_path / "lab" / "evidence" / "cp01.txt")
    assert missing["exists"] is False
    assert missing["text"] == ""

    written = service.write_current_evidence(
        GREEN_TEXT,
        expected_version=missing["version"],
    )

    assert written["exists"] is True
    assert written["text"] == GREEN_TEXT
    assert written["version"] != missing["version"]
    assert service.verify_current_checkpoint()["status"] == "pass"


def test_legacy_closeout_draft_preserves_unified_action_identity(
    tmp_path: Path,
    monkeypatch,
):
    action_id = "checkpoint:phase2-t0-01:phase2-t0-01-cp01"
    card = {
        **_card(tmp_path),
        "kind": "task",
        "execution_model": "checkpoint-closure-v1",
        "action_id": action_id,
        "focus_step": {"id": "phase2-t0-01-cp01"},
    }
    service = _use_card(monkeypatch, card)

    prepared = service.prepare_current_closeout(use_ai=False)

    assert prepared["draft"]["action_id"] == action_id
    assert prepared["draft"]["execution_model"] == "checkpoint-closure-v1"


def test_current_evidence_rejects_stale_version(tmp_path: Path, monkeypatch):
    from study_trace.web_api.etag import StateConflict

    service = _use_card(monkeypatch, _card(tmp_path))
    stale = service.read_current_evidence()["version"]
    service.write_current_evidence("first", expected_version=stale)

    with pytest.raises(StateConflict):
        service.write_current_evidence("second", expected_version=stale)


def test_current_evidence_rejects_checkpoint_path_escape(tmp_path: Path, monkeypatch):
    from study_trace.workspace import WorkspaceError

    service = _use_card(monkeypatch, _card(tmp_path, evidence="../outside.txt"))

    with pytest.raises(WorkspaceError):
        service.read_current_evidence()


def test_capability_evidence_uses_the_task_level_evidence_file(
    tmp_path: Path,
    monkeypatch,
):
    init_capability_repository(tmp_path)
    service = _use_card(monkeypatch, _capability_card(tmp_path))

    evidence = service.read_current_evidence()

    assert evidence["path"].endswith("evidence\\phase2-t0-01.txt") or evidence[
        "path"
    ].endswith("evidence/phase2-t0-01.txt")
    assert evidence["exists"] is True
    assert evidence["action_id"] == "task:phase2-t0-01:r2:capability-gate"


def test_review_action_cannot_open_task_evidence_or_closeout(
    tmp_path: Path,
    monkeypatch,
):
    from study_trace.daily_plan import DailyPlanError

    init_capability_repository(tmp_path)
    card = {
        **_capability_card(tmp_path),
        "kind": "review",
        "action_id": "review:attempt:theory:s0",
    }
    service = _use_card(monkeypatch, card)

    with pytest.raises(DailyPlanError, match="复习动作"):
        service.read_current_evidence()


def test_cli_verification_uses_capability_evidence_contract(
    tmp_path: Path,
    monkeypatch,
):
    init_capability_repository(tmp_path)
    _stop_capability_timer()
    service = _use_card(monkeypatch, _capability_card(tmp_path))

    result = service.verify_selected_checkpoint(work_root=tmp_path)

    assert result["status"] == "pass"
    assert result["schema"] == "task-evidence-v2"
    assert result["action_id"] == "task:phase2-t0-01:r2:capability-gate"


def test_capability_confirmation_rejects_protected_browser_fields(
    tmp_path: Path,
    monkeypatch,
):
    from study_trace import ai_checkin

    init_capability_repository(tmp_path)
    _stop_capability_timer()
    service = _use_card(monkeypatch, _capability_card(tmp_path))
    prepared = service.prepare_current_closeout(use_ai=False)

    with pytest.raises(ai_checkin.CheckinError, match="不允许"):
        service.confirm_current_closeout(
            prepared["draft"]["draft_id"],
            {
                "confirmed": True,
                "outcome": "done",
                "evidence_level": "independent",
            },
            expected_version=prepared["version"],
        )
