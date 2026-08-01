import json
from pathlib import Path

import pytest

from study_trace import syllabus
from study_trace.daily_plan import (
    DailyPlanError,
    build_daily_plan,
    format_markdown,
    load_catalog,
)


def _task(task_id: str, *, track: str = "required", topic_id: str = "topic-1") -> dict:
    checkpoints = [
        {
            "id": f"{task_id}-cp01",
            "title": "先写预测",
            "practice": "不看答案独立写下预测",
            "evidence": "evidence/cp01.txt",
            "revision": 1,
            "supersedes": [],
            "evidence_schema": "green-evidence-v1",
        },
        {
            "id": f"{task_id}-cp02",
            "title": "运行并保存证据",
            "practice": "独立运行并解释观察结果",
            "evidence": "evidence/cp02.txt",
            "revision": 1,
            "supersedes": [],
            "evidence_schema": "green-evidence-v1",
        },
    ]
    return {
        "id": task_id,
        "milestone": "T0",
        "title": f"任务 {task_id}",
        "mode": "挑战",
        "track": track,
        "source_section": "2.3 T0",
        "source_ref": "phase2-t0",
        "workdir": "~/work/lab",
        "theory": [{"topic_id": topic_id, "title": "理论主题", "sections": ["目标小节"]}],
        "theory_gate": {
            "required_sections": ["目标小节"],
            "verification": "exercise_or_oral",
            "oral_prompts": ["解释目标"],
        },
        "note_policy": {
            "personal": "joplin",
            "code_documents": [],
            "evidence_files": ["evidence/cp01.txt", "evidence/cp02.txt"],
        },
        "goal": "完成任务",
        "outputs": ["main.c", "evidence/cp01.txt", "evidence/cp02.txt"],
        "steps": [item["title"] for item in checkpoints],
        "checkpoints": checkpoints,
        "observation": "只记录事实",
        "done": ["证据非空", "口述通过"],
        "aliases": ["测试任务"],
        "revision": 1,
        "supersedes": [],
        "verify_command": "./verify.sh",
    }


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    catalog = {
        "schema_version": 3,
        "catalog_revision": "2026-08-01",
        "phase": 2,
        "name": "阶段二",
        "source_document": "02.md",
        "assistant_plan_id": "plan-1",
        "rules": [],
        "weekly_target": {
            "minimum_done": 10,
            "maximum_done": 12,
            "count_only_confirmed_done": True,
            "reviews_count_toward_target": False,
        },
        "review_policy": {
            "interval_days": [1, 7, 30],
            "failure_action": "reinforcement",
        },
        "evidence_contract": {
            "schema": "green-evidence-v1",
            "required_fields": [
                "command",
                "exit_code",
                "prediction",
                "observation",
                "actual_result",
                "conclusion",
            ],
            "task_completion_requires": ["git_commit", "verify_command"],
        },
        "completion_contract": {
            "theory_gate": True,
            "practice": True,
            "nonempty_evidence_file": True,
            "confirmed_record": True,
            "manual_phase_advance": True,
        },
        "tasks": [
            _task("phase2-t0-01"),
            _task("phase2-t0-02"),
            _task("phase2-t4-01", track="enhancement"),
        ],
    }
    path = tmp_path / "phase2_tasks.json"
    path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def assistant_plan() -> dict:
    return {
        "contractVersion": syllabus.STUDY_TRACE_THEORY_CONTRACT_VERSION,
        "plan": {
            "id": "plan-1",
            "topics": [{
                "id": "topic-1",
                "title": "理论主题",
                "detailAvailable": True,
                "studied": True,
                "timeSpentSeconds": 120,
                "answeredExercises": 1,
                "correctExercises": 1,
                "incorrectExercises": 0,
            }],
        },
    }


def _record(task_id: str, checkpoint_id: str, *, outcome: str = "partial") -> dict:
    return {
        "type": "study",
        "authority": "confirmed_closeout_v1",
        "task_id": task_id,
        "outcome": outcome,
        "checkpoint_results": {checkpoint_id: "done"},
    }


def test_schema_v3_requires_owned_checkpoint_fields(catalog_file: Path):
    catalog = json.loads(catalog_file.read_text(encoding="utf-8"))
    del catalog["tasks"][0]["note_policy"]
    catalog_file.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(DailyPlanError, match="note_policy"):
        load_catalog(catalog_file)


def test_schema_v3_preserves_checkpoint_practice_and_evidence(catalog_file: Path):
    catalog = json.loads(catalog_file.read_text(encoding="utf-8"))
    checkpoint = catalog["tasks"][0]["checkpoints"][0]
    checkpoint["practice"] = "不看答案独立写出线程入口函数"
    checkpoint["evidence"] = "evidence/cp01.txt"
    catalog_file.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    loaded = load_catalog(catalog_file)

    current = loaded["tasks"][0]["checkpoints"][0]
    assert current["practice"] == "不看答案独立写出线程入口函数"
    assert current["evidence"] == "evidence/cp01.txt"


@pytest.mark.parametrize("field", ["practice", "evidence"])
def test_schema_v3_rejects_checkpoints_without_practice_and_evidence(
    catalog_file: Path,
    field: str,
):
    catalog = json.loads(catalog_file.read_text(encoding="utf-8"))
    del catalog["tasks"][0]["checkpoints"][0][field]
    catalog_file.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(DailyPlanError, match=field):
        load_catalog(catalog_file)


@pytest.mark.parametrize(
    "field",
    ["catalog_revision", "weekly_target", "review_policy", "evidence_contract"],
)
def test_schema_v3_requires_root_policy_fields(catalog_file: Path, field: str):
    catalog = json.loads(catalog_file.read_text(encoding="utf-8"))
    del catalog[field]
    catalog_file.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(DailyPlanError, match=field):
        load_catalog(catalog_file)


def test_schema_v3_policies_are_exposed_on_daily_plan(catalog_file: Path, assistant_plan: dict):
    plan = build_daily_plan(catalog_path=catalog_file, records=[], assistant_plan=assistant_plan)

    assert plan["catalog_revision"] == "2026-08-01"
    assert plan["weekly_target"]["minimum_done"] == 10
    assert plan["review_policy"]["interval_days"] == [1, 7, 30]
    assert plan["evidence_contract"]["schema"] == "green-evidence-v1"


def test_supported_injected_theory_envelope_is_consumed(
    catalog_file: Path,
    assistant_plan: dict,
):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan=assistant_plan,
    )

    topic = plan["cards"][0]["theory"][0]
    assert topic["available"] is True
    assert topic["topic_studied"] is True
    assert plan["cards"][0]["closure_contract"]["theory_gate_blocked"] is False


def test_completion_contract_is_required_and_drives_the_card(
    catalog_file: Path, assistant_plan: dict
):
    catalog = json.loads(catalog_file.read_text(encoding="utf-8"))
    catalog["completion_contract"]["manual_phase_advance"] = False
    catalog_file.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan=assistant_plan,
    )

    assert plan["cards"][0]["closure_contract"]["phase_advance_is_manual"] is False


def test_duplicate_task_and_checkpoint_ids_are_rejected(catalog_file: Path):
    catalog = json.loads(catalog_file.read_text(encoding="utf-8"))
    catalog["tasks"].append(catalog["tasks"][0])
    catalog_file.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    with pytest.raises(DailyPlanError, match="任务 id 重复"):
        load_catalog(catalog_file)


def test_first_unfinished_checkpoint_is_the_only_card(catalog_file: Path, assistant_plan: dict):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan=assistant_plan,
        readiness="normal",
    )

    assert len(plan["cards"]) == 1
    assert plan["cards"][0]["id"] == "phase2-t0-01"
    assert plan["cards"][0]["current_checkpoint"]["id"] == "phase2-t0-01-cp01"
    assert plan["cards"][0]["action_id"] == (
        "checkpoint:phase2-t0-01:phase2-t0-01-cp01"
    )


def test_theory_link_uses_the_running_default_frontend_port(
    catalog_file: Path,
    assistant_plan: dict,
):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan=assistant_plan,
    )

    assert plan["cards"][0]["theory"][0]["url"] == (
        "http://127.0.0.1:5270/#/plan/plan-1/topic/topic-1?practice=1"
    )


def test_completed_checkpoint_advances_but_does_not_complete_task(catalog_file: Path, assistant_plan: dict):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[_record("phase2-t0-01", "phase2-t0-01-cp01")],
        assistant_plan=assistant_plan,
    )

    assert plan["cards"][0]["id"] == "phase2-t0-01"
    assert plan["cards"][0]["current_checkpoint"]["id"] == "phase2-t0-01-cp02"


def test_task_advances_only_after_all_checkpoints_and_done_outcome(catalog_file: Path, assistant_plan: dict):
    records = [
        _record("phase2-t0-01", "phase2-t0-01-cp01"),
        _record("phase2-t0-01", "phase2-t0-01-cp02", outcome="done"),
    ]
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=records,
        assistant_plan=assistant_plan,
    )

    assert plan["cards"][0]["id"] == "phase2-t0-02"


def test_readiness_changes_guidance_not_task_order(catalog_file: Path, assistant_plan: dict):
    low = build_daily_plan(
        catalog_path=catalog_file, records=[], assistant_plan=assistant_plan, readiness="low"
    )
    high = build_daily_plan(
        catalog_path=catalog_file, records=[], assistant_plan=assistant_plan, readiness="high"
    )

    assert low["cards"][0]["id"] == high["cards"][0]["id"]
    assert "同一检查点继续" in low["flex_guidance"]
    assert "领取下一个" in high["flex_guidance"]


def test_enhancement_track_is_independent(catalog_file: Path, assistant_plan: dict):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan=assistant_plan,
        track="enhancement",
    )
    assert plan["cards"][0]["id"] == "phase2-t4-01"


def test_missing_assistant_topic_degrades_without_completing_theory(catalog_file: Path):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan={
            "contractVersion": syllabus.STUDY_TRACE_THEORY_CONTRACT_VERSION,
            "plan": {"id": "plan-1", "topics": []},
        },
    )
    topic = plan["cards"][0]["theory"][0]
    assert topic["available"] is False
    assert topic["topic_studied"] is False
    assert any("缺少 study-assistant 主题" in item for item in plan["warnings"])


def test_theory_reference_failure_blocks_theory_gate_but_keeps_practice_card(catalog_file: Path):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan={
            "contractVersion": syllabus.STUDY_TRACE_THEORY_CONTRACT_VERSION,
            "plan": {
                "id": "plan-1",
                "topics": [{"id": "different-id", "title": "理论主题"}],
            },
        },
    )

    card = plan["cards"][0]
    assert card["current_checkpoint"]["practice"] == "不看答案独立写下预测"
    assert card["theory"][0]["available"] is False
    assert card["closure_contract"]["theory_gate_blocked"] is True
    assert any("topic-1" in item for item in plan["warnings"])


def test_missing_theory_contract_warns_and_keeps_practice_card(catalog_file: Path, monkeypatch):
    monkeypatch.setattr(
        syllabus,
        "_request_assistant_json",
        lambda *args: {"plan": {"id": "plan-1", "topics": []}},
    )

    plan = build_daily_plan(catalog_path=catalog_file, records=[])

    card = plan["cards"][0]
    assert card["current_checkpoint"]["practice"] == "不看答案独立写下预测"
    assert card["closure_contract"]["theory_gate_blocked"] is True
    assert any("合同版本" in item for item in plan["warnings"])


@pytest.mark.parametrize("version", [None, "study-trace-theory-v0"])
def test_injected_theory_payload_requires_supported_contract_version(
    catalog_file: Path,
    version: str | None,
):
    payload = {"plan": {"id": "plan-1", "topics": []}}
    if version is not None:
        payload["contractVersion"] = version

    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan=payload,
    )

    card = plan["cards"][0]
    assert card["theory"][0]["available"] is False
    assert card["closure_contract"]["theory_gate_blocked"] is True
    assert any("合同版本" in item for item in plan["warnings"])


def test_markdown_exposes_flex_stop_time_and_closure(catalog_file: Path, assistant_plan: dict):
    plan = build_daily_plan(
        catalog_path=catalog_file,
        records=[],
        assistant_plan=assistant_plan,
        readiness="high",
        stop_at="22:10",
    )
    text = format_markdown(plan)
    assert "最晚收尾时间：`22:10`" in text
    assert "非空证据文件和确认记录缺一不可" in text
    assert "独立实践：不看答案独立写下预测" in text
    assert "当前证据：`evidence/cp01.txt`" in text
    assert "现在只做：`先写预测`" in text


def test_real_catalog_contains_required_tcp_observation_and_optional_enhancements():
    catalog = load_catalog()
    by_id = {task["id"]: task for task in catalog["tasks"]}
    assert catalog["schema_version"] == 4
    assert by_id["phase2-t0-01"]["execution_model"] == "task-capability-v1"
    assert {
        task["execution_model"]
        for task in catalog["tasks"]
        if task["id"] != "phase2-t0-01"
    } == {"checkpoint-closure-v1"}
    assert by_id["phase2-n1-09"]["track"] == "required"
    assert {by_id[key]["track"] for key in ("phase2-t4-01", "phase2-t4-02", "phase2-t4-03")} == {"enhancement"}
    assert all(task["checkpoints"] for task in catalog["tasks"])
