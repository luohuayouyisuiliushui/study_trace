"""集成测试：端到端全流程 + 边界值测试（pytest 版）

覆盖 check_integration_raw.py 的全部场景，使用 pytest fixture 隔离数据。
外部联动（study-assistant、STATUS.md）通过 mock 隔离。
"""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from study_trace import storage
from study_trace.analyze import (get_status, get_report, summarize_records,
                                 get_detailed_analysis, set_summary_file)
from study_trace.profile import calculate_completeness


# ── fixtures ───────────────────────────────────────────

@pytest.fixture
def temp_env(tmp_path: Path):
    """临时目录替代数据目录和 summary 文件，隔离测试"""
    old_base = storage._BASE
    storage._BASE = tmp_path
    storage.BASE = tmp_path
    storage.set_data_dir(tmp_path / "data")
    storage.MARKER_FILE = tmp_path / ".reasonix" / "pending-checkin.json"
    (tmp_path / ".reasonix").mkdir(parents=True, exist_ok=True)
    old_summary = set_summary_file.__globals__.get("SUMMARY_FILE")
    set_summary_file(tmp_path / "data" / "summary.json")
    yield tmp_path
    storage._BASE = old_base
    storage.BASE = old_base
    storage.set_data_dir(old_base / "data")
    storage.MARKER_FILE = old_base / ".reasonix" / "pending-checkin.json"
    set_summary_file(old_summary)


@pytest.fixture(autouse=True)
def mock_external():
    """Mock 所有外部联动（study-assistant、STATUS.md），避免测试超时

    这些集成在 analyze.get_report() 和 get_status() 中被调用，
    真实环境可能因路径解析或文件 I/O 导致测试不稳定。
    """
    patches = [
        patch("study_trace.syllabus.check_assistant_status",
              return_value={"connected": False, "plan_count": 0}),
        patch("study_trace.syllabus.load_all_plans", return_value=[]),
        patch("study_trace.syllabus.format_syllabus", return_value=""),
        patch("study_trace.syllabus.get_today_assistant_time",
              return_value={"seconds": 0, "hours": 0, "topics": []}),
        patch("study_trace.syllabus.match_topic", return_value=None),
        patch("study_trace.syllabus.get_exercise_stats",
              return_value={"correct": 0, "total": 0, "rate": 0, "by_plan": {}}),
        patch("study_trace.syllabus.get_time_log_stats",
              return_value={"total_hours": 0, "per_plan": {}}),
        patch("study_trace.status_md.compare_plan_vs_actual",
              return_value={"plan": "", "actual": ""}),
        patch("study_trace.status_md.get_today_entry", return_value=None),
        patch("study_trace.plan_progress.get_plan_progress", return_value=None),
        patch("study_trace.status_md.get_status_path", return_value=None),
    ]
    for p in patches:
        p.start()
    yield
    for p in patches:
        p.stop()


# ── 1. 空系统全流程 ─────────────────────────────────

class TestEmptySystem:
    """空系统下的全流程"""

    def test_empty_records(self, temp_env, mock_external):
        r = storage.load_all()
        assert r == []

    def test_empty_status(self, temp_env, mock_external):
        status = get_status([])
        assert status["total_records"] == 0

    def test_empty_report(self, temp_env, mock_external):
        report = get_report([])
        assert "# 📊" in report
        assert "概览" in report

    def test_empty_detailed_analysis(self, temp_env, mock_external):
        da = get_detailed_analysis([])
        assert da == {}

    def test_empty_completeness(self, temp_env, mock_external):
        ci = calculate_completeness([])
        # 画像完整度包含状态文件中的已有回答，空记录时不一定为 0
        assert isinstance(ci["completeness"], (int, float))
        assert "completeness" in ci


# ── 2. 多种类型记录 ─────────────────────────────────

class TestRecordTypes:
    """添加各种类型的记录并验证"""

    def test_add_study_full(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 2.5, "blocks": [1, 2],
            "content": "epoll 学习", "category": "理论 | 编码",
            "stuck_point": "ET/LT 模式区别", "next_start": "继续epoll",
            "status": "一般",
            "mastery": 3, "material_type": ["教材/文档", "编码练习"],
            "action_type": ["阅读", "跟敲代码"],
            "sleep_hours": 7.0, "exercise_correct": 6, "exercise_total": 8,
        })
        records = storage.load_all()
        assert len(records) == 1
        r = records[0]
        assert r["mastery"] == 3
        assert r["material_type"] == ["教材/文档", "编码练习"]
        assert r["action_type"] == ["阅读", "跟敲代码"]
        assert r["sleep_hours"] == 7.0
        assert r["exercise_correct"] == 6
        assert r["exercise_total"] == 8
        assert "理论" in r["category"]

    def test_add_rest(self, temp_env, mock_external):
        storage.add_record({"type": "rest", "rest_reason": "太累了"})
        records = storage.load_all()
        assert len(records) == 1
        assert records[0]["type"] == "rest"

    def test_add_minimal_study(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": None, "blocks": [],
            "content": "", "category": "", "stuck_point": "", "status": "",
        })
        records = storage.load_all()
        assert len(records) == 1
        assert records[0]["type"] == "study"


# ── 3. report 各章节完整性 ──────────────────────────

class TestReportSections:
    """验证 report 包含关键章节"""

    def test_all_sections_present(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 2.5, "blocks": [1, 2],
            "content": "epoll 学习", "category": "理论 | 编码",
            "stuck_point": "ET/LT 模式区别", "status": "一般",
            "mastery": 3, "material_type": ["教材/文档"],
            "action_type": ["阅读"],
            "sleep_hours": 7.0, "exercise_correct": 6, "exercise_total": 8,
        })
        records = storage.load_all()
        report = get_report(records)
        for sec in ["概览", "卡点追踪", "画像完整度", "学习趋势",
                     "学习风格分析"]:
            assert sec in report

    def test_stuck_point_in_report(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 1.0, "blocks": [1],
            "content": "调试", "category": "编码",
            "stuck_point": "ET/LT 模式区别", "status": "一般",
        })
        records = storage.load_all()
        report = get_report(records)
        assert "ET/LT" in report


# ── 4. summarize_records 扩展字段 ──────────────────

class TestSummarizeExtended:
    """验证摘要中的扩展字段"""

    def test_extended_fields(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 2.5, "blocks": [1, 2],
            "content": "epoll", "category": "理论 | 编码",
            "status": "一般",
            "mastery": 3, "material_type": ["教材/文档", "编码练习"],
            "action_type": ["阅读", "跟敲代码"],
            "sleep_hours": 7.0,
        })
        records = storage.load_all()
        summary = summarize_records(records, "测试")
        assert summary.get("mastery_avg") == 3.0
        assert "教材/文档" in summary.get("material_distribution", {})
        assert "阅读" in summary.get("action_type_distribution", {})
        assert summary.get("sleep_avg") == 7.0

    def test_exercise_accuracy(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 1.0, "blocks": [1],
            "content": "练习", "category": "刷题",
            "exercise_correct": 6, "exercise_total": 8, "status": "一般",
        })
        records = storage.load_all()
        da = get_detailed_analysis(records)
        assert da.get("exercise_accuracy") == 75.0


# ── 5. detailed_analysis ───────────────────────────

class TestDetailedAnalysis:
    """验证增强分析"""

    def test_daily_trend(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 2.0, "blocks": [1],
            "content": "学习", "status": "一般",
        })
        records = storage.load_all()
        da = get_detailed_analysis(records)
        assert len(da.get("daily_trend", [])) == 7

    def test_learning_style(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 2.0, "blocks": [1, 2, 3],
            "content": "集中学习", "status": "流畅",
        })
        records = storage.load_all()
        da = get_detailed_analysis(records)
        assert da.get("learning_style") is not None


# ── 6. 极限值 ──────────────────────────────────────

class TestEdgeCases:
    """边界和极限情况"""

    def test_large_duration(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 99999,
            "blocks": [1, 2, 3, 4, 5, 6],
            "content": "极限测试", "category": "编码",
        })
        r = storage.load_all()[0]
        assert r["duration_hours"] == 99999

    def test_rest_only_report(self, temp_env, mock_external):
        """纯休息记录时 report 不崩溃"""
        storage.set_data_dir(temp_env / "data_rest")
        storage.add_record({"type": "rest", "rest_reason": "假期"})
        records = storage.load_all()
        report = get_report(records)
        assert "# 📊" in report

    def test_mixed_records_count(self, temp_env, mock_external):
        storage.add_record({"type": "study", "duration_hours": 2.0,
                            "blocks": [1], "content": "a", "status": "流畅"})
        storage.add_record({"type": "rest", "rest_reason": "休息"})
        storage.add_record({"type": "study", "duration_hours": 1.0,
                            "blocks": [2], "content": "b", "status": "一般"})
        records = storage.load_all()
        assert len(records) == 3
        assert sum(1 for r in records if r["type"] == "study") == 2
        assert sum(1 for r in records if r["type"] == "rest") == 1


# ── 7. 数据持久化 ──────────────────────────────────

class TestPersistence:
    """验证数据跨加载不丢失"""

    def test_round_trip(self, temp_env, mock_external):
        storage.add_record({
            "type": "study", "duration_hours": 2.5, "blocks": [1, 2],
            "content": "epoll", "category": "编码",
            "mastery": 3, "sleep_hours": 7.0,
            "status": "一般",
        })
        storage.add_record({"type": "rest", "rest_reason": "休息"})
        saved = storage.load_all()
        assert len(saved) == 2
        assert saved[0]["type"] == "rest"
        assert saved[1]["mastery"] == 3
