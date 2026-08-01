"""测试 analyze.py 新增功能：报告生成、辅助函数、syllabus 集成"""
import json
import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from freezegun import freeze_time

from study_trace import analyze, storage, syllabus as syllabus_mod


# ── fixture ────────────────────────────────────────────

@pytest.fixture
def temp_data(tmp_path: Path):
    """隔离数据目录"""
    old_base = storage.BASE
    old_summary = analyze.SUMMARY_FILE
    storage._BASE = tmp_path
    storage.BASE = tmp_path
    storage.set_data_dir(tmp_path / "data")
    storage.MARKER_FILE = tmp_path / ".reasonix" / "pending-checkin.json"
    analyze.set_summary_file(tmp_path / "data" / "summary.json")
    yield tmp_path
    storage._BASE = old_base
    storage.BASE = old_base
    storage.set_data_dir(old_base / "data")
    storage.MARKER_FILE = old_base / ".reasonix" / "pending-checkin.json"
    analyze.set_summary_file(old_summary)


def _make_record(date: str, **overrides) -> dict:
    r = {
        "type": "study", "duration_hours": 2.0,
        "duration_source": "study_trace_timer", "blocks": [1, 2],
        "content": f"学习 {date}", "category": "编码",
        "stuck_point": "无", "next_start": "",
        "rest_reason": "", "notes": "",
        "mastery": None, "material_type": None, "action_type": None,
        "sleep_hours": None, "exercise_correct": None, "exercise_total": None,
        "plan_id": None,
        "date": date, "weekday": "周一", "created_at": f"{date} 10:00:00",
    }
    r.update(overrides)
    return r


# ── _ascii_bar / _ascii_bar_chart ─────────────────────

class TestAsciiBar:
    def test_normal(self):
        bar = analyze._ascii_bar(5, 10)
        assert "█" in bar
        assert "░" in bar
        assert len(bar) == 20

    def test_max_value(self):
        bar = analyze._ascii_bar(10, 10)
        assert "░" not in bar  # 全满
        assert bar.count("█") == 20

    def test_zero(self):
        bar = analyze._ascii_bar(0, 10)
        assert "█" not in bar  # 全空
        assert bar.count("░") == 20

    def test_all_zero_max(self):
        """max_val=0 时不除以零"""
        bar = analyze._ascii_bar(0, 0)
        assert bar == "░" * 20

    def test_rounding(self):
        bar = analyze._ascii_bar(1, 3)
        assert len(bar) == 20
        assert "█" in bar


class TestAsciiBarChart:
    def test_normal(self):
        items = [("A", 10), ("B", 5), ("C", 2)]
        chart = analyze._ascii_bar_chart(items, title="测试")
        assert "测试" in chart
        assert "A" in chart
        assert "B" in chart

    def test_sorted_by_value(self):
        items = [("A", 2), ("B", 10), ("C", 5)]
        chart = analyze._ascii_bar_chart(items, title="")
        lines = [l for l in chart.split("\n") if l.strip()]
        # 排序后第一行应为值最大的 B
        assert len(lines) == 3
        assert lines[0].startswith("  B"), f"Expected B first, got: {lines[0]}"

    def test_empty(self):
        assert analyze._ascii_bar_chart([]) == ""

    def test_single_item(self):
        chart = analyze._ascii_bar_chart([("X", 1)])
        assert "X" in chart


# ── get_detailed_analysis ─────────────────────────────

class TestGetDetailedAnalysis:
    def test_empty_records(self):
        result = analyze.get_detailed_analysis([])
        assert result == {}

    def test_daily_trend(self):
        records = [_make_record("2026-07-06", duration_hours=2.0)]
        result = analyze.get_detailed_analysis(records)
        assert "daily_trend" in result
        assert len(result["daily_trend"]) == 7  # 7天

    def test_learning_style_concentrated(self):
        """集中式：单天多个块"""
        records = [_make_record("2026-07-06", duration_hours=6.0, blocks=[1, 2, 3, 4, 5, 6])]
        result = analyze.get_detailed_analysis(records)
        assert "集中" in result.get("learning_style", "")

    def test_exercise_accuracy(self):
        records = [_make_record("2026-07-06", exercise_correct=8, exercise_total=10)]
        result = analyze.get_detailed_analysis(records)
        assert result["exercise_accuracy"] == 80.0

    def test_exercise_accuracy_no_data(self):
        records = [_make_record("2026-07-06", exercise_correct=None, exercise_total=None)]
        result = analyze.get_detailed_analysis(records)
        assert result["exercise_accuracy"] is None

    def test_review_ratio(self):
        records = [
            _make_record("2026-07-05", category="理论"),
            _make_record("2026-07-06", category="复习"),
        ]
        result = analyze.get_detailed_analysis(records)
        assert result["review_ratio"] > 0

    def test_block_heat(self):
        records = [_make_record("2026-07-06", blocks=[1, 3, 5, 7])]
        result = analyze.get_detailed_analysis(records)
        assert len(result["block_heat"]) == 7
        assert ("⑦22:20", 2.0) in result["block_heat"]


# ── get_report ────────────────────────────────────────

class TestGetReport:
    def test_empty_records(self):
        report = analyze.get_report([])
        assert "# 📊 学习周报" in report
        assert "概览" in report

    def test_with_normal_records(self, temp_data):
        storage.add_record({
            "type": "study", "duration_hours": 2.0, "blocks": [1, 2],
            "content": "测试学习", "category": "理论", "stuck_point": "无",
            "mastery": None, "material_type": None,
            "action_type": None, "sleep_hours": None,
            "exercise_correct": None, "exercise_total": None,
        })
        records = storage.load_all()
        report = analyze.get_report(records)
        assert "概览" in report
        assert "测试学习" in report

    def test_rest_only_records(self, temp_data):
        storage.add_record({"type": "rest", "rest_reason": "休息"})
        records = storage.load_all()
        report = analyze.get_report(records)
        assert "概览" in report  # 不崩溃

    def test_includes_stuck_points(self):
        from freezegun import freeze_time
        with freeze_time("2026-07-08"):  # 周三，本周[7/6, 7/13)，记录落在此范围
            records = [
                _make_record("2026-07-07", stuck_point="fork 不熟"),
                _make_record("2026-07-06", stuck_point="fork 不熟"),
            ]
            report = analyze.get_report(records)
            assert "fork 不熟" in report

    def test_includes_task_mode_and_support_level(self):
        from freezegun import freeze_time

        with freeze_time("2026-07-08"):
            records = [
                _make_record(
                    "2026-07-07",
                    task_mode="挑战",
                    support_level="独立",
                ),
                _make_record(
                    "2026-07-06",
                    task_mode="稳固",
                    support_level="查文档",
                ),
                _make_record(
                    "2026-07-05",
                    task_mode="挑战",
                    support_level="独立",
                ),
            ]

            report = analyze.get_report(records)

        assert "任务模式分布" in report
        assert "挑战: 2次" in report
        assert "稳固: 1次" in report
        assert "支持层级分布" in report
        assert "独立: 2次" in report
        assert "查文档: 1次" in report
        assert "**任务模式**: 挑战" in report
        assert "**支持层级**: 独立" in report

    def test_large_duration_does_not_crash(self):
        records = [_make_record("2026-07-06", duration_hours=999999)]
        report = analyze.get_report(records)
        # ASCII bar 对大值应当正常工作
        assert "999999" in report or "概览" in report

    def test_report_skips_malformed_records_and_uses_latest_created_at(self):
        records = [
            None,
            _make_record("2026-07-07", duration_hours="bad"),
            _make_record(
                "2026-07-07",
                content="earlier same-day record",
                created_at="2026-07-07 10:00:00",
            ),
            _make_record(
                "2026-07-07",
                content="later same-day record",
                created_at="2026-07-07 22:00:00",
            ),
        ]

        report = analyze.get_report(records)

        assert "**最新**: later same-day record" in report
        assert "**总记录数**: 2 条" in report


# ── get_syllabus ──────────────────────────────────────

class TestGetSyllabus:
    def test_empty_plans(self):
        # study-assistant Server 不可用时降级为空理论数据。
        with patch(
            "study_trace.syllabus._request_assistant_json",
            side_effect=syllabus_mod.AssistantWriteError("offline"),
        ):
            syllabus_mod.clear_plans_cache()
            result = analyze.get_syllabus()
            assert "未找到学习计划" in result["syllabus_text"]
            syllabus_mod.clear_plans_cache()

    def test_handles_exception_gracefully(self):
        with patch("study_trace.syllabus.load_all_plans", side_effect=RuntimeError("mock")):
            result = analyze.get_syllabus()
            assert "读取学习计划失败" in result["syllabus_text"]


# ── _get_syllabus_line ────────────────────────────────

class TestGetSyllabusLine:
    def test_no_plans(self):
        assert analyze._get_syllabus_line([]) == ""

    def test_with_plans(self):
        from study_trace.syllabus import get_plan_summary
        mock_plans = [
            {"id": "1", "name": "计划A", "topics": [
                {"id": "t1", "done": True}, {"id": "t2", "done": False}]},
        ]
        line = analyze._get_syllabus_line(mock_plans)
        assert "计划A" in line
        assert "1/2" in line


# ── get_overview 增强 ─────────────────────────────────

class TestGetStatusEnhanced:
    def test_no_records(self):
        overview = analyze.get_overview([])
        assert overview["total_records"] == 0
        assert overview["latest"] is None

    def test_with_new_fields(self, temp_data):
        storage.add_record({
            "type": "study", "duration_hours": 2.0, "blocks": [1],
            "content": "测试新字段", "category": "编码", "stuck_point": "无",
            "mastery": 4,
            "material_type": ["视频教程", "编码练习"],
            "action_type": ["观看", "跟敲代码"],
            "sleep_hours": 7.5,
            "exercise_correct": None, "exercise_total": None,
        })
        records = storage.load_all()
        overview = analyze.get_overview(records)
        latest = overview["latest"]
        assert latest["mastery"] == 4
        assert latest["material_type"] == ["视频教程", "编码练习"]
        assert latest["action_type"] == ["观看", "跟敲代码"]
        assert latest["sleep_hours"] == 7.5

    def test_with_new_fields_old_string_format(self, temp_data):
        """向后兼容：旧版字符串格式仍能正常保存和读取"""
        storage.add_record({
            "type": "study", "duration_hours": 1.5, "blocks": [1],
            "content": "兼容旧格式", "category": "理论", "stuck_point": "无",
            "mastery": 3,
            "material_type": "教材/文档",
            "action_type": "阅读",
            "sleep_hours": 8.0,
        })
        records = storage.load_all()
        overview = analyze.get_overview(records)
        latest = overview["latest"]
        assert latest["material_type"] == "教材/文档"
        assert latest["action_type"] == "阅读"


# ── summarize_records 扩展维度 ────────────────────────

class TestSummarizeRecordsExtended:
    def test_with_mastery(self):
        records = [
            _make_record("2026-07-06", mastery=4),
            _make_record("2026-07-05", mastery=3),
        ]
        summary = analyze.summarize_records(records, "测试")
        assert summary["mastery_avg"] == 3.5
        assert "3" in summary["mastery_distribution"]
        assert "4" in summary["mastery_distribution"]

    def test_with_material_and_action(self):
        records = [
            _make_record("2026-07-06", material_type="教材/文档", action_type="阅读"),
            _make_record("2026-07-05", material_type=["视频教程", "编码练习"], action_type=["观看", "跟敲代码"]),
        ]
        summary = analyze.summarize_records(records, "测试")
        assert summary["material_distribution"]["教材/文档"] == 1
        assert summary["material_distribution"]["视频教程"] == 1
        assert summary["action_type_distribution"]["阅读"] == 1
        assert summary["action_type_distribution"]["观看"] == 1

    def test_with_sleep(self):
        records = [
            _make_record("2026-07-06", sleep_hours=8.0),
            _make_record("2026-07-05", sleep_hours=6.0),
        ]
        summary = analyze.summarize_records(records, "测试")
        assert summary["sleep_avg"] == 7.0

    def test_mixed_null_values(self):
        records = [
            _make_record("2026-07-06", mastery=None, material_type=None, sleep_hours=None),
        ]
        summary = analyze.summarize_records(records, "测试")
        # 不应包含空维度的 key
        assert "mastery_avg" not in summary
        assert "sleep_avg" not in summary
