import datetime as dt
import hashlib
import json
from pathlib import Path

import pytest

from study_trace import catalog
from study_trace.daily_plan import build_daily_plan
from study_trace.daily_plan import load_catalog as load_daily_catalog


def _legacy_task(task_id: str) -> dict:
    checkpoint = {
        "id": f"{task_id}-cp01",
        "revision": 1,
        "supersedes": [],
        "title": "运行旧检查点",
        "practice": "独立运行并解释结果",
        "evidence": "evidence/cp01.txt",
        "evidence_schema": "green-evidence-v1",
    }
    return {
        "id": task_id,
        "revision": 1,
        "supersedes": [],
        "execution_model": "checkpoint-closure-v1",
        "milestone": "T0",
        "title": "旧任务",
        "mode": "稳固",
        "track": "required",
        "source_section": "2.3 T0",
        "source_ref": "phase2-t0",
        "workdir": "~/work/lab",
        "theory": [{"topic_id": "topic-1", "title": "理论", "sections": ["小节"]}],
        "theory_gate": {
            "required_sections": ["小节"],
            "verification": "exercise_or_oral",
            "oral_prompts": ["解释小节"],
        },
        "goal": "完成旧任务",
        "outputs": ["main.c", "evidence/cp01.txt"],
        "steps": [checkpoint["title"]],
        "checkpoints": [checkpoint],
        "observation": "只记录事实",
        "done": ["证据通过"],
        "aliases": ["旧任务"],
        "note_policy": {
            "personal": "joplin",
            "code_documents": [],
            "evidence_files": ["evidence/cp01.txt"],
        },
        "verify_command": "./verify.sh",
    }


def _capability_task() -> dict:
    task_id = "phase2-t0-01"
    return {
        "id": task_id,
        "revision": 2,
        "supersedes": [],
        "execution_model": "task-capability-v1",
        "task_role": "foundation",
        "capability_ids": ["phase2-thread-lifecycle"],
        "entry_policy": "quick-revalidation-v1",
        "milestone": "T0",
        "title": "create/join 最小生命周期",
        "mode": "稳固",
        "track": "required",
        "source_section": "2.3 T0",
        "source_ref": "phase2-t0",
        "workdir": "~/work/lab",
        "theory": [{"topic_id": "topic-1", "title": "理论", "sections": ["小节"]}],
        "theory_gate": {
            "required_sections": ["小节"],
            "verification": "exercise_or_oral",
            "oral_prompts": ["闭卷解释生命周期"],
        },
        "goal": "独立创建线程并 join",
        "outputs": ["create-and-join.c", "evidence/phase2-t0-01.txt"],
        "steps": ["严格编译并运行"],
        "checkpoints": [{
            "id": f"{task_id}-cp01",
            "revision": 2,
            "supersedes": [],
            "title": "严格编译并运行",
            "action": "运行旧成果并解释输出",
            "evidence_hint": "最终只生成任务级证据包",
        }],
        "observation": "输出顺序可变化",
        "done": ["独立实践与理论均通过"],
        "aliases": ["create/join"],
        "note_policy": {
            "personal": "joplin",
            "code_documents": [],
            "evidence_files": ["evidence/phase2-t0-01.txt"],
        },
        "verify_command": "./verify.sh",
        "capability_gate": {
            "theory_mode": "closed-book-oral",
            "practice_challenge": "不查看旧实现，独立编写并运行三次。",
            "allowed_resources": ["compiler", "man-pages"],
            "forbidden_resources": ["generative-ai", "existing-solution"],
            "focus_step_id": f"{task_id}-cp01",
            "evidence_file": "evidence/phase2-t0-01.txt",
            "required_outputs": ["create-and-join.c"],
            "required_runs": 3,
        },
    }


def _v4_catalog(canonical_path: Path) -> dict:
    return {
        "schema_version": 4,
        "catalog_revision": "phase2-pilot.1",
        "phase": 2,
        "name": "阶段二",
        "source_document": "02.md",
        "assistant_plan_id": "plan-1",
        "rules": [],
        "scheduling_policy": {
            "single_action": True,
            "stop_at_blocks_new_actions": True,
        },
        "review_policy": {
            "dimensions": ["theory", "practice"],
            "pass_intervals_days": [1, 3, 7, 14, 30],
            "failure_action": "reinforcement",
            "daily_priority_limit": 1,
        },
        "evidence_contracts": {
            "checkpoint-closure-v1": {
                "schema": "green-evidence-v1",
                "required_fields": [
                    "command", "exit_code", "prediction", "observation",
                    "actual_result", "conclusion",
                ],
                "task_completion_requires": ["git_commit", "verify_command"],
            },
            "task-capability-v1": {
                "schema": "task-evidence-v2",
                "automatic_fields": [
                    "verifier", "files", "git_binding", "timer_session",
                    "catalog_revision", "task_revision",
                ],
                "human_fields": [
                    "prediction", "observation", "conclusion", "support_level",
                    "generative_help_used",
                ],
                "task_completion_requires": [
                    "theory_passed", "independent_practice", "artifact_binding",
                    "stopped_timer", "user_confirmation",
                ],
            },
        },
        "phase_exit_policy": {"active_model": "required-tasks-v1"},
        "completion_contract": {
            "theory_gate": True,
            "practice": True,
            "nonempty_evidence_file": True,
            "confirmed_record": True,
            "manual_phase_advance": True,
        },
        "projection_metadata": {
            "canonical_file": canonical_path.name,
            "canonical_sha256": hashlib.sha256(canonical_path.read_bytes()).hexdigest(),
            "compiler_version": "phase2-catalog-compiler-v2",
        },
        "tasks": [_capability_task(), _legacy_task("phase2-t0-02")],
    }


def _write_v4(tmp_path: Path) -> tuple[dict, Path, Path]:
    canonical_path = tmp_path / "phase2_catalog.json"
    canonical_path.write_text('{"schema_version":5}\n', encoding="utf-8")
    runtime = _v4_catalog(canonical_path)
    runtime_path = tmp_path / "phase2_tasks.json"
    runtime_path.write_text(
        json.dumps(runtime, ensure_ascii=False), encoding="utf-8"
    )
    return runtime, runtime_path, canonical_path


def test_runtime_v4_requires_explicit_models_and_matching_projection_hash(tmp_path: Path):
    _, runtime_path, canonical_path = _write_v4(tmp_path)

    loaded = catalog.load_catalog(runtime_path)

    assert loaded["schema_version"] == 4
    assert loaded["tasks"][0]["execution_model"] == "task-capability-v1"
    assert loaded["tasks"][1]["execution_model"] == "checkpoint-closure-v1"

    canonical_path.write_text(
        '{"schema_version":5,"changed":true}\n', encoding="utf-8"
    )
    with pytest.raises(catalog.CatalogError, match="canonical.*SHA-256"):
        catalog.load_catalog(runtime_path)


def test_runtime_v4_never_guesses_a_missing_execution_model(tmp_path: Path):
    runtime, runtime_path, _ = _write_v4(tmp_path)
    del runtime["tasks"][1]["execution_model"]
    runtime_path.write_text(
        json.dumps(runtime, ensure_ascii=False), encoding="utf-8"
    )

    with pytest.raises(catalog.CatalogError, match="execution_model"):
        catalog.load_catalog(runtime_path)


def test_runtime_v4_rejects_model_specific_checkpoint_fields(tmp_path: Path):
    runtime, runtime_path, _ = _write_v4(tmp_path)
    runtime["tasks"][0]["checkpoints"][0]["evidence"] = "evidence/cp01.txt"
    runtime_path.write_text(
        json.dumps(runtime, ensure_ascii=False), encoding="utf-8"
    )

    with pytest.raises(catalog.CatalogError, match="task-capability-v1.*evidence"):
        catalog.load_catalog(runtime_path)


def test_daily_plan_compatibility_entry_uses_the_shared_adapter(tmp_path: Path):
    _, runtime_path, _ = _write_v4(tmp_path)

    loaded = load_daily_catalog(runtime_path)

    assert loaded["schema_version"] == 4
    assert loaded["tasks"][0]["execution_model"] == "task-capability-v1"


def test_runtime_v4_daily_plan_exposes_one_capability_action(tmp_path: Path):
    _, runtime_path, _ = _write_v4(tmp_path)
    assistant_plan = {
        "contractVersion": "study-trace-theory-v1",
        "plan": {
            "id": "plan-1",
            "topics": [{
                "id": "topic-1",
                "title": "理论",
                "detailAvailable": True,
                "studied": True,
                "timeSpentSeconds": 60,
                "answeredExercises": 1,
                "correctExercises": 1,
                "incorrectExercises": 0,
            }],
        },
    }

    plan = build_daily_plan(
        catalog_path=runtime_path,
        records=[],
        assistant_plan=assistant_plan,
        work_root=tmp_path / "work",
    )

    assert "weekly_target" not in plan
    assert plan["review_policy"]["pass_intervals_days"] == [1, 3, 7, 14, 30]
    assert len(plan["cards"]) == 1
    card = plan["cards"][0]
    assert card["catalog_revision"] == plan["catalog_revision"]
    assert card["action_id"] == "task:phase2-t0-01:r2:capability-gate"
    assert card["current_action"] == "不查看旧实现，独立编写并运行三次。"
    assert card["focus_step"]["id"] == "phase2-t0-01-cp01"
    assert card["practice_state"] == "unverified"
    assert "checkpoint_position" not in card
    assert "检查点" not in plan["flex_guidance"]


def test_runtime_v4_daily_plan_enforces_the_stop_boundary(tmp_path: Path):
    _, runtime_path, _ = _write_v4(tmp_path)

    plan = build_daily_plan(
        catalog_path=runtime_path,
        records=[],
        assistant_plan=None,
        date="2026-08-01",
        stop_at="22:10",
        now=dt.datetime(2026, 8, 1, 22, 10),
        work_root=tmp_path / "work",
    )

    assert plan["stop_boundary_reached"] is True
    assert plan["cards"][0]["new_action_blocked"] is True
    assert plan["cards"][0]["current_action"] == "停止计时并收尾当前动作。"


def test_runtime_v4_keeps_legacy_action_fields_after_pilot_task_closes(tmp_path: Path):
    _, runtime_path, _ = _write_v4(tmp_path)
    records = [{
        "type": "study",
        "record_schema": "task-attempt-v2",
        "authority": "confirmed_closeout_v2",
        "task_id": "phase2-t0-01",
        "task_revision": 2,
        "theory_result": "passed",
        "practice_result": "passed",
        "evidence_level": "independent",
        "outcome": "done",
    }]

    plan = build_daily_plan(
        catalog_path=runtime_path,
        records=records,
        assistant_plan=None,
        work_root=tmp_path / "work",
    )

    card = plan["cards"][0]
    assert card["task_id"] == "phase2-t0-02"
    assert card["execution_model"] == "checkpoint-closure-v1"
    assert card["current_checkpoint"]["id"] == "phase2-t0-02-cp01"
    assert card["action_id"] == "checkpoint:phase2-t0-02:phase2-t0-02-cp01"
    assert "weekly_target" not in plan


def test_runtime_v4_daily_plan_prioritizes_one_due_adaptive_review(tmp_path: Path):
    _, runtime_path, _ = _write_v4(tmp_path)
    records = [{
        "type": "study",
        "record_id": "attempt-t0-01",
        "record_schema": "task-attempt-v2",
        "authority": "confirmed_closeout_v2",
        "task_id": "phase2-t0-01",
        "task_revision": 2,
        "execution_model": "task-capability-v1",
        "catalog_revision": "phase2-pilot.1",
        "date": "2026-08-01",
        "theory_result": "passed",
        "practice_result": "passed",
        "evidence_level": "independent",
        "outcome": "done",
    }]

    plan = build_daily_plan(
        catalog_path=runtime_path,
        records=records,
        assistant_plan=None,
        date="2026-08-02",
        work_root=tmp_path / "work",
    )

    card = plan["cards"][0]
    assert card["kind"] == "review"
    assert card["action_id"].startswith("review:attempt-t0-01:")
    assert card["task_id"] == "phase2-t0-01"
    assert card["dimension"] in {"theory", "practice"}


def _gate_error(tmp_path: Path, mutate) -> str:
    runtime, runtime_path, _ = _write_v4(tmp_path)
    mutate(runtime["tasks"][0]["capability_gate"])
    runtime_path.write_text(
        json.dumps(runtime, ensure_ascii=False), encoding="utf-8"
    )
    with pytest.raises(catalog.CatalogError) as excinfo:
        catalog.load_catalog(runtime_path)
    return str(excinfo.value)


def test_runtime_v4_requires_owned_focus_step_in_capability_gate(tmp_path):
    assert "focus_step" in _gate_error(tmp_path, lambda gate: gate.pop("focus_step_id"))
    assert "focus_step" in _gate_error(
        tmp_path, lambda gate: gate.update({"focus_step_id": "phase2-t0-02-cp01"})
    )
    assert "focus_step" in _gate_error(
        tmp_path, lambda gate: gate.update({"focus_step_id": "not-a-checkpoint"})
    )


def test_runtime_v4_rejects_invalid_gate_theory_mode_and_challenge(tmp_path):
    assert "theory_mode" in _gate_error(
        tmp_path, lambda gate: gate.update({"theory_mode": "open-book"})
    )
    assert "practice_challenge" in _gate_error(
        tmp_path, lambda gate: gate.update({"practice_challenge": "   "})
    )


def test_runtime_v4_rejects_invalid_resource_enumeration(tmp_path):
    assert "allowed_resources" in _gate_error(
        tmp_path, lambda gate: gate.update({"allowed_resources": ["compiler", "compiler"]})
    )
    assert "allowed_resources" in _gate_error(
        tmp_path, lambda gate: gate.update({"allowed_resources": [""]})
    )
    assert "forbidden_resources" in _gate_error(
        tmp_path, lambda gate: gate.update({"forbidden_resources": "generative-ai"})
    )
    assert "allowed_resources" in _gate_error(
        tmp_path, lambda gate: gate.update({"allowed_resources": ["internet"]})
    )
    assert "allowed_resources" in _gate_error(
        tmp_path, lambda gate: gate.update({"allowed_resources": [{"name": "compiler"}]})
    )


def test_runtime_v4_allows_empty_resource_arrays(tmp_path):
    runtime, runtime_path, _ = _write_v4(tmp_path)
    runtime["tasks"][0]["capability_gate"].update({
        "allowed_resources": [],
        "forbidden_resources": [],
    })
    runtime_path.write_text(
        json.dumps(runtime, ensure_ascii=False), encoding="utf-8"
    )

    assert catalog.load_catalog(runtime_path)["tasks"][0]["id"] == "phase2-t0-01"


def test_capability_action_never_falls_back_to_first_checkpoint():
    from study_trace.actions import select_action

    task = _capability_task()
    del task["capability_gate"]["focus_step_id"]
    state = {
        "task_id": task["id"],
        "track": "required",
        "execution_model": "task-capability-v1",
        "complete": False,
        "theory_state": "not_passed",
        "practice_state": "unverified",
        "review_state": "none",
        "artifact_state": "unknown",
        "revalidation_candidate": False,
    }
    with pytest.raises(ValueError, match="focus_step"):
        select_action(
            {"tasks": [task]}, [state], [], "normal", None, dt.date(2026, 8, 2)
        )


def test_runtime_v4_daily_plan_filters_stale_task_revision_sources(tmp_path):
    _, runtime_path, _ = _write_v4(tmp_path)
    records = [
        {
            "type": "study",
            "record_id": "attempt-r2",
            "record_schema": "task-attempt-v2",
            "authority": "confirmed_closeout_v2",
            "task_id": "phase2-t0-01",
            "task_revision": 2,
            "execution_model": "task-capability-v1",
            "catalog_revision": "phase2-pilot.0",
            "date": "2026-08-01",
            "theory_result": "passed",
            "practice_result": "passed",
            "evidence_level": "independent",
            "outcome": "done",
        },
        {
            "type": "study",
            "record_id": "attempt-r1",
            "record_schema": "task-attempt-v2",
            "authority": "confirmed_closeout_v2",
            "task_id": "phase2-t0-01",
            "task_revision": 1,
            "execution_model": "task-capability-v1",
            "catalog_revision": "phase2-pilot.1",
            "date": "2026-08-01",
            "theory_result": "passed",
            "practice_result": "passed",
            "evidence_level": "independent",
            "outcome": "done",
        },
    ]

    plan = build_daily_plan(
        catalog_path=runtime_path,
        records=records,
        assistant_plan=None,
        date="2026-08-02",
        work_root=tmp_path / "work",
    )

    # 同任务旧 task_revision（r1）被过滤；旧 catalog_revision 但当前 task
    # revision（r2）仍可复习——全局 catalog revision 改变不使能力失效。
    assert {item["source_record_id"] for item in plan["review_queue"]} == {
        "attempt-r2"
    }
