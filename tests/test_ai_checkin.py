import datetime as dt
import subprocess
from pathlib import Path

import pytest

from study_trace import ai_checkin, session_timer, storage
from tests.test_task_evidence import (
    capability_action,
    capability_task,
    init_capability_repository,
)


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
        "goal": "验证线程生命周期",
        "workdir": "~/work/lab",
        "outputs": ["main.c", "evidence/run.txt"],
        "checkpoints": [
            {
                "id": "phase2-t0-01-cp01",
                "title": "预测",
                "evidence_schema": "green-evidence-v1",
            },
            {
                "id": "phase2-t0-01-cp02",
                "title": "运行",
                "evidence_schema": "green-evidence-v1",
            },
        ],
        "verify_command": "./verify.sh",
    }


def _card(checkpoint: int = 0) -> dict:
    task = _task()
    return {
        "task": task,
        "current_checkpoint": task["checkpoints"][checkpoint],
        "theory": [],
        "closure_contract": {
            "requires_theory_gate": True,
            "theory_gate_blocked": False,
        },
    }


def _stopped_session(checkpoint_id: str) -> None:
    start = dt.datetime(2026, 7, 29, 10, 0, tzinfo=dt.timezone.utc)
    session_timer.start("phase2-t0-01", checkpoint_id, now=start)
    session_timer.stop(now=start + dt.timedelta(minutes=30))


def test_prepare_only_promotes_nonempty_green_files(tmp_path: Path):
    workdir = tmp_path / "lab"
    (workdir / "evidence").mkdir(parents=True)
    (workdir / "main.c").write_text("int main(void){}", encoding="utf-8")
    (workdir / "evidence" / "run.txt").write_text(GREEN_TEXT, encoding="utf-8")
    _stopped_session("phase2-t0-01-cp01")

    draft = ai_checkin.prepare_checkin(_card(), use_ai=False, work_root=tmp_path)

    assert draft["evidence"] == [str(workdir / "evidence" / "run.txt")]
    assert draft["session"]["state"] == "stopped"


def test_save_requires_confirmation_stopped_timer_theory_and_green(tmp_path: Path):
    workdir = tmp_path / "lab"
    workdir.mkdir(parents=True)
    source = workdir / "main.c"
    source.write_text("source is not proof", encoding="utf-8")
    draft = ai_checkin.prepare_checkin(_card(), use_ai=False, work_root=tmp_path)
    draft.update({"outcome": "done", "theory_gate_passed": True, "evidence": [str(source)]})

    with pytest.raises(ai_checkin.CheckinError, match="明确确认"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=False, work_root=tmp_path)
    with pytest.raises(ai_checkin.CheckinError, match="结束当前任务"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)

    _stopped_session("phase2-t0-01-cp01")
    draft = ai_checkin.prepare_checkin(_card(), use_ai=False, work_root=tmp_path)
    draft.update({"outcome": "done", "theory_gate_passed": True, "evidence": [str(source)]})
    with pytest.raises(ai_checkin.CheckinError, match="Green"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)


def test_each_checkpoint_closes_independently_and_final_one_closes_task(tmp_path: Path):
    green = tmp_path / "lab" / "evidence" / "run.txt"
    green.parent.mkdir(parents=True)
    commit = _init_repository(tmp_path / "lab")
    green.write_text(GREEN_TEXT.replace("abcdef1", commit), encoding="utf-8")

    _stopped_session("phase2-t0-01-cp01")
    first = ai_checkin.prepare_checkin(_card(0), use_ai=False, work_root=tmp_path)
    first.update({
        "outcome": "done",
        "outcome_summary": "完成预测",
        "theory_gate_passed": True,
        "evidence": [str(green)],
    })
    first_record = ai_checkin.save_confirmed(
        first, _card(0), confirmed=True, work_root=tmp_path
    )
    assert first_record["outcome"] == "partial"
    assert first_record["authority"] == "confirmed_closeout_v1"
    assert first_record["checkpoint_results"]["phase2-t0-01-cp01"] == "done"
    assert first_record["next_checkpoint"] == "phase2-t0-01-cp02"

    _stopped_session("phase2-t0-01-cp02")
    second = ai_checkin.prepare_checkin(_card(1), use_ai=False, work_root=tmp_path)
    second.update({
        "outcome": "done",
        "outcome_summary": "完成运行",
        "theory_gate_passed": True,
        "evidence": [str(green)],
    })
    second_record = ai_checkin.save_confirmed(
        second, _card(1), confirmed=True, work_root=tmp_path
    )
    assert second_record["outcome"] == "done"
    assert second_record["next_checkpoint"] == ""
    assert len(storage.load_all()) == 2


def test_draft_persistence_does_not_write_learning_log():
    draft = {
        "schema_version": 1,
        "draft_id": "draft-1",
        "task_id": "phase2-t0-01",
    }
    path = ai_checkin.save_draft(draft)
    assert ai_checkin.load_draft(path) == draft
    assert storage.load_all() == []


def test_model_output_only_updates_allowlisted_draft_fields(monkeypatch):
    _stopped_session("phase2-t0-01-cp01")
    monkeypatch.setattr(
        ai_checkin,
        "_call_model",
        lambda bundle, config: {
            "outcome_summary": "模型草稿",
            "support_level": "查文档",
            "questions": ["是否真的运行通过？"],
            "theory_gate_passed": True,
            "outcome": "done",
        },
    )

    draft = ai_checkin.prepare_checkin(_card(), use_ai=True)
    assert draft["outcome_summary"] == "模型草稿"
    assert draft["support_level"] == "查文档"
    assert draft["questions"] == ["是否真的运行通过？"]
    assert draft["theory_gate_passed"] is False
    assert draft["outcome"] == "partial"


def test_model_green_candidate_keeps_only_cited_allowlisted_artifacts(
    tmp_path: Path,
    monkeypatch,
):
    green = tmp_path / "lab" / "evidence" / "run.txt"
    green.parent.mkdir(parents=True)
    green.write_text(GREEN_TEXT, encoding="utf-8")
    _stopped_session("phase2-t0-01-cp01")
    foreign = str((tmp_path / "foreign.txt").resolve())
    monkeypatch.setattr(
        ai_checkin,
        "_call_model",
        lambda bundle, config: {
            "green_draft": {
                "status": "candidate",
                "summary": "结构化证据字段完整。",
                "claims": [
                    {"claim": "命令退出为零", "evidence_ref": str(green)},
                    {"claim": "读取了越界文件", "evidence_ref": foreign},
                ],
                "missing_checks": [],
                "evidence_refs": [str(green), foreign],
                "confidence": 5,
                "outcome": "done",
            },
            "outcome": "done",
            "theory_gate_passed": True,
        },
    )

    draft = ai_checkin.prepare_checkin(
        _card(), use_ai=True, work_root=tmp_path
    )

    assert draft["green_draft"] == {
        "status": "candidate",
        "summary": "结构化证据字段完整。",
        "claims": [{"claim": "命令退出为零", "evidence_ref": str(green)}],
        "missing_checks": [],
        "evidence_refs": [str(green)],
        "confidence": 1.0,
    }
    assert draft["outcome"] == "partial"
    assert draft["theory_gate_passed"] is False


def test_missing_deterministic_facts_force_ai_candidate_to_needs_review(
    tmp_path: Path,
    monkeypatch,
):
    green = tmp_path / "lab" / "evidence" / "run.txt"
    green.parent.mkdir(parents=True)
    green.write_text("schema: green-evidence-v1\nexit_code: 0\n", encoding="utf-8")
    monkeypatch.setattr(
        ai_checkin,
        "_call_model",
        lambda bundle, config: {
            "green_draft": {
                "status": "candidate",
                "summary": "看起来通过。",
                "claims": [{"claim": "已通过", "evidence_ref": str(green)}],
                "missing_checks": [],
                "evidence_refs": [str(green)],
                "confidence": 0.9,
            }
        },
    )

    draft = ai_checkin.prepare_checkin(
        _card(), use_ai=True, work_root=tmp_path
    )

    assert draft["green_draft"]["status"] == "needs_review"
    assert any("command" in item for item in draft["green_draft"]["missing_checks"])


def _ready_done_draft(tmp_path: Path, checkpoint: int = 0) -> dict:
    green = tmp_path / "lab" / "evidence" / "run.txt"
    green.parent.mkdir(parents=True, exist_ok=True)
    green.write_text(GREEN_TEXT, encoding="utf-8")
    checkpoint_id = _task()["checkpoints"][checkpoint]["id"]
    _stopped_session(checkpoint_id)
    draft = ai_checkin.prepare_checkin(
        _card(checkpoint), use_ai=False, work_root=tmp_path
    )
    draft.update({
        "outcome": "done",
        "theory_gate_passed": True,
        "evidence": [str(green)],
    })
    return draft


def test_closeout_rejects_evidence_not_declared_by_the_current_task(tmp_path: Path):
    draft = _ready_done_draft(tmp_path)
    foreign = tmp_path / "other-task" / "evidence" / "not-evidence.txt"
    foreign.parent.mkdir(parents=True)
    foreign.write_text("unrelated", encoding="utf-8")
    draft["evidence"] = [str(foreign)]

    with pytest.raises(ai_checkin.CheckinError, match="任务声明的产物"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)


def test_save_reassesses_green_after_the_ai_draft_was_prepared(tmp_path: Path):
    draft = _ready_done_draft(tmp_path)
    green = Path(draft["evidence"][0])
    green.write_text("schema: green-evidence-v1\nexit_code: 0\n", encoding="utf-8")
    draft["green_draft"] = {
        "status": "candidate",
        "summary": "模型此前认为通过",
        "claims": [],
        "missing_checks": [],
        "evidence_refs": [str(green)],
        "confidence": 1.0,
    }

    with pytest.raises(ai_checkin.CheckinError, match="结构化 Green"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)


def test_checkpoint_results_are_derived_and_future_injection_cannot_close_task(tmp_path: Path):
    draft = _ready_done_draft(tmp_path)
    draft["checkpoint_results"] = {
        "phase2-t0-01-cp01": "done",
        "phase2-t0-01-cp02": "done",
        "other-task-cp01": "done",
    }

    record = ai_checkin.save_confirmed(
        draft, _card(), confirmed=True, work_root=tmp_path
    )

    assert record["checkpoint_results"] == {"phase2-t0-01-cp01": "done"}
    assert record["outcome"] == "partial"
    assert record["next_checkpoint"] == "phase2-t0-01-cp02"


def test_closeout_uses_persisted_timer_session_not_editable_session_fields(tmp_path: Path):
    draft = _ready_done_draft(tmp_path)
    draft["session"]["elapsed_seconds"] = 999999
    draft["session"]["task_id"] = "forged-task"

    record = ai_checkin.save_confirmed(
        draft, _card(), confirmed=True, work_root=tmp_path
    )

    assert record["duration_hours"] == 0.5
    assert record["task_id"] == "phase2-t0-01"


def test_closeout_rejects_unpersisted_and_reused_timer_sessions(tmp_path: Path):
    draft = _ready_done_draft(tmp_path)
    draft["session"]["session_id"] = "never-persisted"
    with pytest.raises(ai_checkin.CheckinError, match="持久化.*计时"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)

    draft = _ready_done_draft(tmp_path)
    ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)
    with pytest.raises(ai_checkin.CheckinError, match="计时会话.*使用"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)


def test_closeout_rejects_a_later_checkpoint_before_the_authoritative_cursor(tmp_path: Path):
    draft = _ready_done_draft(tmp_path, checkpoint=1)

    with pytest.raises(ai_checkin.CheckinError, match="当前检查点"):
        ai_checkin.save_confirmed(draft, _card(), confirmed=True, work_root=tmp_path)


def test_closeout_rejects_green_owned_by_a_different_checkpoint(tmp_path: Path):
    task = _task()
    task["outputs"] = [
        "main.c", "evidence/cp01.txt", "evidence/cp02.txt"
    ]
    task["checkpoints"][0]["evidence"] = "evidence/cp01.txt"
    task["checkpoints"][1]["evidence"] = "evidence/cp02.txt"
    cp02_green = tmp_path / "lab" / "evidence" / "cp02.txt"
    cp02_green.parent.mkdir(parents=True)
    cp02_green.write_text("future green", encoding="utf-8")
    _stopped_session("phase2-t0-01-cp01")
    draft = ai_checkin.prepare_checkin(
        {"task": task, "current_checkpoint": task["checkpoints"][0], "theory": []},
        use_ai=False,
        work_root=tmp_path,
    )
    draft.update({
        "outcome": "done",
        "theory_gate_passed": True,
        "evidence": [str(cp02_green)],
    })

    with pytest.raises(ai_checkin.CheckinError, match="当前检查点声明的证据"):
        ai_checkin.save_confirmed(
            draft,
            {**_card(), "task": task},
            confirmed=True,
            work_root=tmp_path,
        )


def _capability_card(tmp_path: Path) -> dict:
    task = capability_task()
    action = capability_action(task)
    return {
        **action,
        "id": task["id"],
        "task": task,
        "workspace_root": str(tmp_path),
        "theory": [],
        "closure_contract": {
            "requires_theory_gate": True,
            "theory_gate_blocked": False,
        },
    }


def _stop_capability_timer() -> dict:
    start = dt.datetime(2026, 8, 1, 20, 0, tzinfo=dt.timezone.utc)
    session_timer.start(
        "phase2-t0-01",
        action_id="task:phase2-t0-01:r2:capability-gate",
        execution_model="task-capability-v1",
        focus_step_id="phase2-t0-01-cp04",
        now=start,
    )
    return session_timer.stop(now=start + dt.timedelta(minutes=20))


def test_v2_closeout_derives_protected_fields_and_recollects_evidence(
    tmp_path: Path,
    monkeypatch,
):
    init_capability_repository(tmp_path)
    _stop_capability_timer()
    card = _capability_card(tmp_path)
    calls = 0

    from study_trace import task_evidence

    actual_collect = task_evidence.collect_task_evidence

    def count_collect(*args, **kwargs):
        nonlocal calls
        calls += 1
        return actual_collect(*args, **kwargs)

    monkeypatch.setattr(task_evidence, "collect_task_evidence", count_collect)
    draft = ai_checkin.prepare_checkin(card, use_ai=False, work_root=tmp_path)
    draft.update(
        {
            "outcome_summary": "独立重写并完成三次严格运行",
            "support_level": "独立",
            "theory_gate_passed": True,
            "theory_notes": "闭卷说明生命周期通过",
            "prediction": "工作线程和主线程输出顺序不固定",
            "observation": "三次运行顺序不同但 join 后正常退出",
            "conclusion": "join 等待目标线程结束，不规定此前打印顺序",
            "generative_help_used": False,
        }
    )

    record = ai_checkin.save_confirmed(
        draft, card, confirmed=True, work_root=tmp_path
    )

    assert record["authority"] == "confirmed_closeout_v2"
    assert record["record_schema"] == "task-attempt-v2"
    assert record["outcome"] == "done"
    assert record["theory_result"] == "passed"
    assert record["practice_result"] == "passed"
    assert record["evidence_level"] == "independent"
    assert record["action_id"] == card["action_id"]
    assert "checkpoint_results" not in record
    assert calls == 2


def test_v2_ai_cannot_claim_independence_or_completion(
    tmp_path: Path,
    monkeypatch,
):
    init_capability_repository(tmp_path)
    _stop_capability_timer()
    monkeypatch.setattr(
        ai_checkin,
        "_call_model",
        lambda *_args, **_kwargs: {
            "outcome_summary": "候选摘要",
            "outcome": "done",
            "theory_result": "passed",
            "practice_result": "passed",
            "evidence_level": "independent",
            "generative_help_used": False,
        },
    )

    draft = ai_checkin.prepare_checkin(
        _capability_card(tmp_path), use_ai=True, work_root=tmp_path
    )

    assert draft["schema_version"] == 2
    assert draft["outcome_summary"] == "候选摘要"
    assert draft["outcome"] == "partial"
    assert draft["theory_result"] == "not_passed"
    assert draft["practice_result"] == "partial"
    assert draft["evidence_level"] == "unverified"


def test_v2_generative_help_caps_passing_practice_at_supported(tmp_path: Path):
    init_capability_repository(tmp_path)
    _stop_capability_timer()
    card = _capability_card(tmp_path)
    draft = ai_checkin.prepare_checkin(card, use_ai=False, work_root=tmp_path)
    draft.update(
        {
            "support_level": "与 AI 协作",
            "theory_gate_passed": True,
            "prediction": "prediction",
            "observation": "observation",
            "conclusion": "conclusion",
            "generative_help_used": True,
        }
    )

    record = ai_checkin.save_confirmed(
        draft, card, confirmed=True, work_root=tmp_path
    )

    assert record["practice_result"] == "passed"
    assert record["evidence_level"] == "supported"
    assert record["outcome"] == "partial"
