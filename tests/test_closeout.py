import datetime as dt
import json
import subprocess
from pathlib import Path

import pytest

from study_trace import ai_checkin, closeout, joplin_api, session_timer, storage
from tests.test_ai_checkin import _capability_card, _stop_capability_timer
from tests.test_task_evidence import init_capability_repository


GREEN_TEXT = """schema: green-evidence-v1
command: ./verify.sh
exit_code: 0
prediction: join waits for the worker
observation: output order changed
actual_result: three runs exited 0
conclusion: join controls reclamation, not print order
git_commit: abcdef1
verify_command: ./verify.sh
"""


def _init_repository(repo: Path) -> str:
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "verify.sh").write_text(
        "#!/usr/bin/env bash\nexit 0\n", encoding="utf-8", newline="\n"
    )
    (repo / "main.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
    for args in (
        ["git", "init"],
        ["git", "config", "user.email", "tests@example.com"],
        ["git", "config", "user.name", "Tests"],
        ["git", "add", "verify.sh", "main.c"],
        ["git", "commit", "-m", "task implementation"],
    ):
        subprocess.run(args, cwd=repo, check=True, capture_output=True, text=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _task() -> dict:
    return {
        "id": "phase2-t0-01",
        "title": "最小线程",
        "workdir": "~/work/lab",
        "outputs": ["evidence/run.txt"],
        "checkpoints": [{
            "id": "phase2-t0-01-cp01",
            "title": "运行",
            "evidence_schema": "green-evidence-v1",
        }],
        "verify_command": "./verify.sh",
    }


def _card(task: dict | None = None, *, theory_gate_blocked: bool = False) -> dict:
    return {
        "task": task or _task(),
        "closure_contract": {
            "requires_theory_gate": True,
            "theory_gate_blocked": theory_gate_blocked,
        },
    }


def _draft(tmp_path: Path) -> dict:
    green = tmp_path / "lab" / "evidence" / "run.txt"
    green.parent.mkdir(parents=True)
    commit = _init_repository(tmp_path / "lab")
    green.write_text(GREEN_TEXT.replace("abcdef1", commit), encoding="utf-8")
    start = dt.datetime(2026, 7, 29, 10, 0, tzinfo=dt.timezone.utc)
    session_timer.start("phase2-t0-01", "phase2-t0-01-cp01", now=start)
    stopped = session_timer.stop(now=start + dt.timedelta(minutes=15))
    return {
        "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "outcome": "done",
        "outcome_summary": "独立运行并解释输出",
        "evidence": [str(green)],
        "blocker": "",
        "next_checkpoint": "",
        "support_level": "独立",
        "theory_gate_passed": True,
        "theory_notes": "口述已纠正",
        "checkpoint_results": {"phase2-t0-01-cp01": "done"},
        "session": stopped,
    }


def test_confirm_closeout_rejects_a_blocked_theory_contract(tmp_path: Path):
    with pytest.raises(ai_checkin.CheckinError, match="理论.*阻断"):
        closeout.confirm_closeout(
            _draft(tmp_path),
            _card(theory_gate_blocked=True),
            confirmed=True,
            work_root=tmp_path,
            sync_joplin=False,
        )


def test_confirm_closeout_has_one_result_for_log_and_joplin(tmp_path: Path, monkeypatch):
    calls = []
    monkeypatch.setattr(joplin_api, "get_or_create_task_note", lambda task: {"id": "note-1"})
    monkeypatch.setattr(
        joplin_api,
        "append_confirmed",
        lambda note_id, markdown, confirmed: calls.append((note_id, markdown, confirmed)) or {},
    )

    receipt = closeout.confirm_closeout(
        _draft(tmp_path), _card(), confirmed=True, work_root=tmp_path
    )

    assert receipt["record"]["joplin_note_id"] == "note-1"
    assert receipt["joplin"]["state"] == "appended"
    assert calls[0][0] == "note-1"
    assert "独立运行并解释输出" in calls[0][1]
    assert len(storage.load_all()) == 1


def test_confirmation_precedes_every_external_side_effect(tmp_path: Path, monkeypatch):
    called = False

    def get_note(task):
        nonlocal called
        called = True
        return {"id": "note-1"}

    monkeypatch.setattr(joplin_api, "get_or_create_task_note", get_note)

    with pytest.raises(ai_checkin.CheckinError, match="明确确认"):
        closeout.confirm_closeout(
            _draft(tmp_path), _card(), confirmed=False, work_root=tmp_path
        )

    assert called is False
    assert storage.load_all() == []


def test_joplin_unavailable_does_not_block_authoritative_record(tmp_path: Path, monkeypatch):
    def unavailable(task):
        raise joplin_api.JoplinError("offline")

    monkeypatch.setattr(joplin_api, "get_or_create_task_note", unavailable)

    receipt = closeout.confirm_closeout(
        _draft(tmp_path), _card(), confirmed=True, work_root=tmp_path
    )

    assert receipt["record"]["outcome"] == "done"
    assert receipt["joplin"] == {
        "state": "unavailable",
        "note_id": None,
        "error": "Joplin 服务不可用",
    }
    assert len(storage.load_all()) == 1


def test_joplin_append_failure_is_a_retryable_receipt(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(joplin_api, "get_or_create_task_note", lambda task: {"id": "note-1"})

    def fail_append(note_id, markdown, confirmed):
        raise joplin_api.JoplinError("append failed")

    monkeypatch.setattr(joplin_api, "append_confirmed", fail_append)

    receipt = closeout.confirm_closeout(
        _draft(tmp_path), _card(), confirmed=True, work_root=tmp_path
    )

    assert receipt["record"]["joplin_note_id"] == "note-1"
    assert receipt["joplin"]["state"] == "failed"
    assert receipt["joplin"]["error"] == "Joplin 同步失败"


def test_authoritative_validation_precedes_joplin_note_creation(tmp_path: Path, monkeypatch):
    draft = _draft(tmp_path)
    foreign = tmp_path / "other" / "evidence" / "run.txt"
    foreign.parent.mkdir(parents=True)
    foreign.write_text("foreign", encoding="utf-8")
    draft["evidence"] = [str(foreign)]
    called = False

    def get_note(_task):
        nonlocal called
        called = True
        return {"id": "note-1"}

    monkeypatch.setattr(joplin_api, "get_or_create_task_note", get_note)

    with pytest.raises(ai_checkin.CheckinError, match="任务声明的产物"):
        closeout.confirm_closeout(
            draft, _card(), confirmed=True, work_root=tmp_path
        )

    assert called is False
    assert storage.load_all() == []


def test_cached_joplin_note_must_belong_to_the_current_task(tmp_path: Path, monkeypatch):
    draft = _draft(tmp_path)
    draft["joplin_note_id"] = "other-task-note"
    checked = []
    created = []
    monkeypatch.setattr(
        joplin_api,
        "get_task_note",
        lambda note_id, task_id: checked.append((note_id, task_id)) or None,
    )
    monkeypatch.setattr(
        joplin_api,
        "get_or_create_task_note",
        lambda task: created.append(task["id"]) or {"id": "correct-note"},
    )
    monkeypatch.setattr(joplin_api, "append_confirmed", lambda *_args, **_kwargs: {})

    receipt = closeout.confirm_closeout(
        draft, _card(), confirmed=True, work_root=tmp_path
    )

    assert checked == [("other-task-note", "phase2-t0-01")]
    assert created == ["phase2-t0-01"]
    assert receipt["record"]["joplin_note_id"] == "correct-note"


def test_prepare_closeout_owns_draft_generation_and_persistence(tmp_path: Path, monkeypatch):
    card = {"task": _task(), "current_checkpoint": _task()["checkpoints"][0]}
    draft = {"draft_id": "draft-1"}
    output = tmp_path / "draft.json"
    calls = []
    monkeypatch.setattr(
        ai_checkin,
        "prepare_checkin",
        lambda actual_card, *, use_ai, work_root: calls.append(
            (actual_card, use_ai, work_root)
        ) or draft,
    )
    monkeypatch.setattr(
        ai_checkin,
        "save_draft",
        lambda actual_draft, path=None: calls.append((actual_draft, path)) or output,
    )

    prepared = closeout.prepare_closeout(
        card, use_ai=False, output=output, work_root=tmp_path
    )

    assert prepared == {"draft": draft, "draft_path": output}
    assert calls == [(card, False, tmp_path), (draft, output)]


def test_confirm_closeout_updates_the_owned_draft_receipt(tmp_path: Path):
    path = tmp_path / "draft.json"
    draft = _draft(tmp_path)
    draft.update({"schema_version": 1, "draft_id": "draft-1"})
    path.write_text(json.dumps(draft), encoding="utf-8")

    receipt = closeout.confirm_closeout(
        draft,
        _card(),
        confirmed=True,
        work_root=tmp_path,
        sync_joplin=False,
        draft_path=path,
    )

    persisted = closeout.load_draft(path)
    assert persisted["saved_record_id"] == receipt["record"]["record_id"]
    assert persisted["saved_at"]
    assert persisted["joplin_sync"] == receipt["joplin"]


def test_callers_use_closeout_workflow_instead_of_ai_checkin_implementation():
    root = Path(__file__).resolve().parents[1]
    for relative in ("study_trace/__main__.py", "study_trace/dashboard.py"):
        source = (root / relative).read_text(encoding="utf-8")
        assert "ai_checkin.prepare_checkin" not in source
        assert "ai_checkin.save_draft" not in source
        assert "ai_checkin.load_draft" not in source


def test_local_record_append_precedes_every_joplin_side_effect(
    tmp_path: Path,
    monkeypatch,
):
    events = []
    actual_save = ai_checkin.save_confirmed

    def save_first(*args, **kwargs):
        record = actual_save(*args, **kwargs)
        events.append("local")
        return record

    def get_note(_task):
        assert len(storage.load_all()) == 1
        events.append("joplin-get")
        return {"id": "note-1"}

    monkeypatch.setattr(ai_checkin, "save_confirmed", save_first)
    monkeypatch.setattr(joplin_api, "get_or_create_task_note", get_note)
    monkeypatch.setattr(
        joplin_api,
        "append_confirmed",
        lambda *_args, **_kwargs: events.append("joplin-append") or {},
    )

    closeout.confirm_closeout(
        _draft(tmp_path), _card(), confirmed=True, work_root=tmp_path
    )

    assert events == ["local", "joplin-get", "joplin-append"]


def test_capability_prepare_and_confirm_collect_evidence_once_each(
    tmp_path: Path,
    monkeypatch,
):
    from study_trace import task_evidence

    init_capability_repository(tmp_path)
    _stop_capability_timer()
    card = _capability_card(tmp_path)
    actual_collect = task_evidence.collect_task_evidence
    calls = 0

    def count_collect(*args, **kwargs):
        nonlocal calls
        calls += 1
        return actual_collect(*args, **kwargs)

    monkeypatch.setattr(task_evidence, "collect_task_evidence", count_collect)
    prepared = closeout.prepare_closeout(card, use_ai=False, work_root=tmp_path)
    draft = prepared["draft"]
    draft.update(
        {
            "support_level": "独立",
            "theory_gate_passed": True,
            "prediction": "prediction",
            "observation": "observation",
            "conclusion": "conclusion",
            "generative_help_used": False,
        }
    )

    closeout.confirm_closeout(
        draft,
        card,
        confirmed=True,
        work_root=tmp_path,
        sync_joplin=False,
    )

    assert calls == 2
