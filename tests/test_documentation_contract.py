from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_phase_six_docs_require_all_three_activation_gates() -> None:
    docs = [
        ROOT / "README.md",
        ROOT / "USAGE.md",
        ROOT / "AGENTS.md",
        ROOT / "DAILY_PLAN.md",
    ]
    gates = [
        "阶段 2 必修任务全部完成",
        "人工确认阶段 2 通过",
        "单独明确激活阶段 6",
    ]

    for path in docs:
        text = path.read_text(encoding="utf-8")
        for gate in gates:
            assert gate in text, f"{path.name} missing gate: {gate}"
        assert "并开启线上实习投递" not in text
        assert "线上实习投递在此后" not in text


def test_active_guides_document_the_accepted_learning_contract() -> None:
    required = [
        "phase2_tasks.json",
        "study-assistant",
        "study_trace",
        "canonical schema v5",
        "runtime schema v4",
        "`phase2-t0-01`",
        "`task-capability-v1`",
        "`phase2-t0-02`",
        "`checkpoint-closure-v1`",
        "`confirmed_closeout_v2`",
        "`task-evidence-v2`",
        "1 / 3 / 7 / 14 / 30",
        "`required-tasks-v1`",
        "人工确认",
    ]
    forbidden = ["10–12", "复验不计入周目标"]

    for path in (ROOT / "README.md", ROOT / "USAGE.md"):
        text = path.read_text(encoding="utf-8")
        for phrase in required:
            assert phrase in text, f"{path.name} missing contract phrase: {phrase}"
        for phrase in forbidden:
            assert phrase not in text, f"{path.name} retains obsolete phrase: {phrase}"


def test_agent_guide_uses_the_dual_catalog_and_pilot_contract() -> None:
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for phrase in (
        "canonical schema v5",
        "runtime schema v4",
        "`phase2-t0-01`",
        "`task-capability-v1`",
        "`phase2-t0-02`",
        "`checkpoint-closure-v1`",
        "`required-tasks-v1`",
        "Web 不允许修改任务目录、配置或凭据",
    ):
        assert phrase in text
    assert "`phase2_tasks.json` 当前使用 schema v3" not in text


def test_active_execution_docs_use_unified_action_language() -> None:
    for path in (
        ROOT / "AGENTS.md",
        ROOT / "README.md",
        ROOT / "USAGE.md",
        ROOT / "DAILY_PLAN.md",
    ):
        text = path.read_text(encoding="utf-8")
        assert "首个未闭环检查点" not in text, path.name
        assert "`task-capability-v1`" in text, path.name


def test_windows_web_lifecycle_is_present_and_keeps_desktop_explicit() -> None:
    for name in (
        "windows-setup.cmd",
        "windows-start.cmd",
        "windows-stop.cmd",
        "desktop.bat",
        "daily_checkin.bat",
    ):
        assert (ROOT / name).is_file(), f"missing Windows launcher: {name}"

    assert "-m study_trace" in (ROOT / "windows-start.cmd").read_text(encoding="utf-8")
    assert "web_process" in (ROOT / "windows-stop.cmd").read_text(encoding="utf-8")
    assert "timer stop" not in (ROOT / "windows-stop.cmd").read_text(encoding="utf-8")
    assert "desktop" in (ROOT / "desktop.bat").read_text(encoding="utf-8")
