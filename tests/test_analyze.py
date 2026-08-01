"""测试 study_trace.analyze 模块"""
import json
import sys
import datetime
from pathlib import Path
from unittest.mock import patch

from freezegun import freeze_time
import pytest

from study_trace import analyze
from study_trace import storage


# ── fixture ────────────────────────────────────────────

@pytest.fixture
def temp_data(tmp_path: Path):
    """临时目录替代数据目录，隔离测试"""
    old_base = storage.BASE
    old_summary_file = analyze.SUMMARY_FILE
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
    analyze.set_summary_file(old_summary_file)


def _make_record(date: str, **overrides) -> dict:
    r = {
        "type": "study", "duration_hours": 2.0,
        "duration_source": "study_trace_timer", "blocks": [1, 2],
        "content": f"学习内容 {date}", "category": "编码",
        "stuck_point": "无", "next_start": "",
        "rest_reason": "", "notes": "",
        "date": date, "weekday": "周一", "created_at": f"{date} 10:00:00",
    }
    r.update(overrides)
    return r


def test_estimate_calibration_uses_actual_hours_without_duplicate_field():
    records = [
        _make_record("2026-07-01", duration_hours=2.0, estimate_minutes=120),
        _make_record("2026-07-02", duration_hours=1.5, estimate_minutes=60),
        _make_record("2026-07-03", duration_hours=3.0),
        {"type": "rest", "date": "2026-07-04", "estimate_minutes": 90},
    ]

    calibration = analyze.get_estimate_calibration(records)

    assert calibration["estimated_records"] == 2
    assert calibration["paired_records"] == 2
    assert calibration["actual_minutes"] == 210.0
    assert calibration["estimated_minutes"] == 180.0
    assert calibration["actual_estimate_ratio"] == 1.167
    assert calibration["median_variance_ratio"] == 0.25


def test_records_in_range_skips_malformed_individual_records():
    valid = _make_record("2026-07-02")
    records = [
        None,
        "not a record",
        {"type": "study", "date": "not-a-date"},
        _make_record("2026-07-02", duration_hours="two"),
        valid,
    ]

    assert analyze.records_in_range(records, "2026-07-01", "2026-07-03") == [valid]


def test_records_in_range_accepts_the_seventh_study_block():
    valid = _make_record("2026-07-02", blocks=[7])
    assert analyze.records_in_range(
        [valid], "2026-07-01", "2026-07-03"
    ) == [valid]


def test_estimate_calibration_ignores_estimate_without_actual():
    calibration = analyze.get_estimate_calibration([
        _make_record("2026-07-01", duration_hours=None, estimate_minutes=90),
    ])
    assert calibration["estimated_records"] == 1
    assert calibration["paired_records"] == 0
    assert calibration["actual_estimate_ratio"] is None


# ── summarize_records ─────────────────────────────────

class TestSummarizeRecords:
    def test_empty(self):
        result = analyze.summarize_records([], "test")
        assert result["total_days"] == 0
        assert result["study_days"] == 0
        assert result["total_hours"] == 0
        assert result["avg_hours_per_study_day"] == 0

    def test_single_record(self):
        records = [_make_record("2026-07-03", duration_hours=3.0)]
        result = analyze.summarize_records(records, "今日")
        assert result["total_days"] == 1
        assert result["study_days"] == 1
        assert result["unique_study_days"] == 1
        assert result["total_hours"] == 3.0
        assert result["avg_hours_per_study_day"] == 3.0

    def test_merges_same_day_hours(self):
        """同一天多条记录时长应合并"""
        records = [
            _make_record("2026-07-03", duration_hours=2.0),
            _make_record("2026-07-03", duration_hours=1.5),
        ]
        result = analyze.summarize_records(records, "test")
        assert result["unique_study_days"] == 1
        assert result["total_hours"] == 3.5
        assert result["days_with_recorded_hours"] == 1
        assert result["avg_hours_per_study_day"] == 3.5

    def test_null_hours_excluded_from_avg(self):
        """duration_hours 为 null 的不计入 avg 分母"""
        records = [
            _make_record("2026-07-02", duration_hours=4.0),
            _make_record("2026-07-03", duration_hours=None),
        ]
        result = analyze.summarize_records(records, "test")
        assert result["total_hours"] == 4.0
        assert result["unique_study_days"] == 2
        assert result["days_with_recorded_hours"] == 1
        assert result["avg_hours_per_study_day"] == 4.0

    def test_rest_records_ignored_in_hours(self):
        """休息日不计入学习天数和时长"""
        records = [
            _make_record("2026-07-03", duration_hours=2.0),
            {"type": "rest", "duration_hours": None, "rest_reason": "累了",
             "date": "2026-07-04", "content": ""},
        ]
        result = analyze.summarize_records(records, "test")
        assert result["study_days"] == 1
        assert result["rest_days"] == 1
        assert result["total_hours"] == 2.0

    def test_timer_total_excludes_and_separately_reports_manual_or_legacy_time(self):
        records = [
            _make_record("2026-07-01", duration_hours=1.25),
            _make_record(
                "2026-07-01", duration_hours=5.0, duration_source="manual"
            ),
            _make_record("2026-07-02", duration_hours=3.0, duration_source=None),
        ]

        result = analyze.summarize_records(records, "test")

        assert result["total_hours"] == 1.2
        assert result["manual_or_legacy_hours"] == 8.0
        assert result["days_with_recorded_hours"] == 1

    def test_outcome_distribution(self):
        records = [
            _make_record("2026-07-01", outcome="done"),
            _make_record("2026-07-02", outcome="partial"),
            _make_record("2026-07-03", outcome="done"),
        ]
        result = analyze.summarize_records(records, "test")
        assert result["outcome_distribution"] == {"done": 2, "partial": 1}

    def test_task_mode_and_support_level_distributions(self):
        records = [
            _make_record("2026-07-01", task_mode="挑战", support_level="独立"),
            _make_record("2026-07-02", task_mode="稳固", support_level="查文档"),
            _make_record("2026-07-03", task_mode="挑战", support_level="独立"),
        ]

        result = analyze.summarize_records(records, "test")

        assert result["task_mode_distribution"] == {"挑战": 2, "稳固": 1}
        assert result["support_level_distribution"] == {"查文档": 1, "独立": 2}

    def test_filters_empty_stuck_points(self):
        records = [
            _make_record("2026-07-01", stuck_point="无"),
            _make_record("2026-07-02", stuck_point="信号处理不懂"),
        ]
        result = analyze.summarize_records(records, "test")
        assert "无" not in result["stuck_points"]
        assert "信号处理不懂" in result["stuck_points"]


# ── _calc_streak ──────────────────────────────────────

class TestCalcStreak:
    def test_empty(self):
        assert analyze._calc_streak([]) == 0

    def test_single_day(self):
        records = [_make_record("2026-07-03")]
        assert analyze._calc_streak(records) == 1

    def test_consecutive_days(self):
        records = [
            _make_record("2026-07-03"),
            _make_record("2026-07-02"),
            _make_record("2026-07-01"),
        ]
        assert analyze._calc_streak(records) == 3

    def test_skips_same_day_duplicate(self):
        """同一天多条记录不打断连续"""
        records = [
            _make_record("2026-07-03"),
            _make_record("2026-07-03"),  # 重复
            _make_record("2026-07-02"),
        ]
        assert analyze._calc_streak(records) == 2

    def test_rest_breaks_streak(self):
        """休息日造成日期断档 → 连续中断"""
        records = [
            _make_record("2026-07-03"),
            {"type": "rest", "rest_reason": "休息", "date": "2026-07-02"},
            _make_record("2026-07-01"),
        ]
        assert analyze._calc_streak(records) == 1


# ── get_overview ──────────────────────────────────────

class TestGetStatus:
    def test_empty(self, temp_data):
        overview = analyze.get_overview()
        assert overview["total_records"] == 0
        assert overview["latest"] is None
        assert overview["study_streak"] == 0

    def test_with_records(self, temp_data):
        storage.add_record(_make_record("2026-07-03", content="abc"))
        overview = analyze.get_overview()
        assert overview["total_records"] == 1
        assert overview["unique_study_days"] == 1
        assert overview["latest"]["content"] == "abc"

    def test_same_day_records_are_sorted_by_created_at(self, temp_data):
        records = [
            _make_record(
                "2026-07-03",
                content="较早记录",
                created_at="2026-07-03 10:00:00",
            ),
            _make_record(
                "2026-07-03",
                content="较晚记录",
                created_at="2026-07-03 22:00:00",
            ),
            _make_record("2026-07-02", content="前一天记录"),
        ]
        overview = analyze.get_overview(records)
        assert overview["total_records"] == 3
        assert overview["unique_study_days"] == 2
        assert overview["latest"]["content"] == "较晚记录"


# ── build_summary ─────────────────────────────────────

class TestBuildSummary:
    def test_build_summary_structure(self, temp_data):
        storage.add_record(_make_record("2026-07-03", duration_hours=2.5))
        summary = analyze.build_summary()
        assert "generated_at" in summary
        assert "overview" in summary
        assert "weekly" in summary
        assert "monthly" in summary
        assert "trends" in summary
        assert "all_records" in summary
        assert summary["overview"]["total_records"] == 1

    def test_summary_all_records_limited_to_30_days(self, temp_data):
        """build_summary 的 all_records 仅包含最近 30 天"""
        # 直接用 save_all 写入一条 60 天前的记录（add_record 会覆盖日期）
        old_date = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()
        storage.save_all([_make_record(old_date, content="too old")])
        summary = analyze.build_summary()
        assert len(summary["all_records"]) == 0

    def test_build_summary_skips_malformed_records_without_rewriting_log(self, temp_data, monkeypatch):
        valid = _make_record(datetime.date.today().isoformat(), content="valid sibling")
        records = [None, {"type": "study", "date": "broken"}, valid]
        monkeypatch.setattr(analyze, "load_records", lambda: records)

        summary = analyze.build_summary()

        assert summary["overview"]["total_records"] == 1
        assert summary["all_records"] == [valid]
        assert records == [None, {"type": "study", "date": "broken"}, valid]


# ── summarize_records 追加维度 ──────────────────────

class TestSummarizeRecordsExtra:
    def test_category_distribution(self):
        """category_distribution 字段正确统计"""
        records = [
            _make_record("2026-07-01", category="编码"),
            _make_record("2026-07-02", category="理论"),
            _make_record("2026-07-03", category="编码"),
        ]
        result = analyze.summarize_records(records, "test")
        assert result["category_distribution"] == {"编码": 2, "理论": 1}

    def test_filters_stuck_point_wu_jilu(self):
        """stuck_point 为 '无记录' 也应被过滤"""
        records = [
            _make_record("2026-07-01", stuck_point="无记录"),
            _make_record("2026-07-02", stuck_point="信号处理不懂"),
        ]
        result = analyze.summarize_records(records, "test")
        assert "无记录" not in result["stuck_points"]
        assert len(result["stuck_points"]) == 1


# ── _calc_streak 追加维度 ───────────────────────────

class TestCalcStreakExtra:
    def test_gap_larger_than_one_day(self):
        """日期断档>1天时连续中断"""
        records = [
            _make_record("2026-07-03"),
            _make_record("2026-07-01"),  # 缺了 7/2 → 间隔2天
        ]
        assert analyze._calc_streak(records) == 1

    def test_all_rest_records(self):
        """全是休息日 → streak=0"""
        records = [
            {"type": "rest", "rest_reason": "累", "date": "2026-07-03"},
            {"type": "rest", "rest_reason": "有事", "date": "2026-07-02"},
        ]
        assert analyze._calc_streak(records) == 0

    def test_mixed_gap_and_duplicate(self):
        """断档+同天重复组合场景"""
        records = [
            _make_record("2026-07-05"),
            _make_record("2026-07-05"),  # 重复
            _make_record("2026-07-04"),
            # 缺 7/3
            _make_record("2026-07-02"),
        ]
        assert analyze._calc_streak(records) == 2  # 7/5-7/4 连续2天，7/2 被打断


# ── get_week_boundaries ─────────────────────────────

class TestWeekBoundaries:
    def test_monday(self):
        with freeze_time("2026-07-06"):  # 周一
            last_monday, monday = analyze.get_week_boundaries()
            assert monday.isoformat() == "2026-07-06"
            assert last_monday.isoformat() == "2026-06-29"

    def test_sunday(self):
        with freeze_time("2026-07-12"):  # 周日
            last_monday, monday = analyze.get_week_boundaries()
            assert monday.isoformat() == "2026-07-06"
            assert last_monday.isoformat() == "2026-06-29"

    def test_wednesday(self):
        with freeze_time("2026-07-08"):  # 周三
            last_monday, monday = analyze.get_week_boundaries()
            assert monday.isoformat() == "2026-07-06"
            assert last_monday.isoformat() == "2026-06-29"


# ── get_month_boundaries ────────────────────────────

class TestMonthBoundaries:
    def test_mid_month(self):
        with freeze_time("2026-07-15"):
            first_last, first_this = analyze.get_month_boundaries()
            assert first_this.isoformat() == "2026-07-01"
            assert first_last.isoformat() == "2026-06-01"

    def test_january(self):
        """跨年测试：1月时上月应为去年12月"""
        with freeze_time("2026-01-15"):
            first_last, first_this = analyze.get_month_boundaries()
            assert first_this.isoformat() == "2026-01-01"
            assert first_last.isoformat() == "2025-12-01"

    def test_first_day_of_month(self):
        with freeze_time("2026-07-01"):
            first_last, first_this = analyze.get_month_boundaries()
            assert first_this.isoformat() == "2026-07-01"
            assert first_last.isoformat() == "2026-06-01"


# ── records_in_range ────────────────────────────────

class TestRecordsInRange:
    def test_excludes_end_date(self):
        """[start, end) 左闭右开，end 当天不应包含"""
        records = [
            _make_record("2026-07-05"),
            _make_record("2026-07-06"),
        ]
        result = analyze.records_in_range(records, "2026-07-05", "2026-07-06")
        assert len(result) == 1
        assert result[0]["date"] == "2026-07-05"

    def test_empty_range(self):
        result = analyze.records_in_range([], "2026-07-01", "2026-07-07")
        assert result == []


# ── get_weekly ──────────────────────────────────────

class TestGetWeekly:
    def test_separates_weeks(self, temp_data):
        with freeze_time("2026-07-08"):  # 周三（记录日期当天，新边界 cap=today+1 不会排除）
            # 本周：7/6(周一)~7/12(周日)，上周：6/29~7/5
            storage.save_all([
                _make_record("2026-07-08", duration_hours=3.0),  # 本周 周三
                _make_record("2026-07-03", duration_hours=2.0),  # 上周 周五
                _make_record("2026-06-28", duration_hours=1.0),  # 上上周（应排除）
            ])
            result = analyze.get_weekly()
            assert result["this_week"]["total_hours"] == 3.0
            assert result["last_week"]["total_hours"] == 2.0
            assert result["this_week"]["label"] == "本周"
            assert result["last_week"]["label"] == "上周"


# ── get_monthly ─────────────────────────────────────

class TestGetMonthly:
    def test_separates_months(self, temp_data):
        with freeze_time("2026-07-15"):
            storage.save_all([
                _make_record("2026-07-10", duration_hours=4.0),  # 本月
                _make_record("2026-06-20", duration_hours=2.0),  # 上月
                _make_record("2026-05-10", duration_hours=1.0),  # 上上月（应排除）
            ])
            result = analyze.get_monthly()
            assert result["this_month"]["total_hours"] == 4.0
            assert result["last_month"]["total_hours"] == 2.0
            assert result["this_month"]["label"] == "本月"
            assert result["last_month"]["label"] == "上月"

    def test_monthly_this_month_excludes_tomorrow(self, temp_data):
        """this_month 结束日期为今天+1，明天的记录不应包含"""
        with freeze_time("2026-07-15"):
            storage.save_all([
                _make_record("2026-07-16", duration_hours=5.0),  # 明天
            ])
            result = analyze.get_monthly()
            assert result["this_month"]["total_hours"] == 0


# ── get_trends ──────────────────────────────────────

class TestGetTrends:
    def test_returns_four_weeks(self, temp_data):
        with freeze_time("2026-07-06"):  # 周一
            # 上周: 6/29~7/5, 上两周: 6/22~6/28, 上三周: 6/15~6/21, 上四周: 6/8~6/14
            storage.save_all([
                _make_record("2026-07-05", duration_hours=1.0),   # 上周
                _make_record("2026-06-25", duration_hours=2.0),   # 上两周
                _make_record("2026-06-18", duration_hours=3.0),   # 上三周
                _make_record("2026-06-10", duration_hours=4.0),   # 上四周
            ])
            result = analyze.get_trends()
            assert len(result["weekly_trend"]) == 4
            assert result["weekly_trend"][0]["total_hours"] == 1.0
            assert result["weekly_trend"][1]["total_hours"] == 2.0
            assert result["weekly_trend"][2]["total_hours"] == 3.0
            assert result["weekly_trend"][3]["total_hours"] == 4.0

    def test_empty_returns_empty_weeks(self, temp_data):
        with freeze_time("2026-07-06"):
            result = analyze.get_trends()
            assert len(result["weekly_trend"]) == 4
            for w in result["weekly_trend"]:
                assert w["total_hours"] == 0


# ── get_overview 追加维度 ───────────────────────────

class TestGetStatusExtra:
    def test_streak_reflects_consecutive_days(self, temp_data):
        with freeze_time("2026-07-06"):
            storage.save_all([
                _make_record("2026-07-06"),
                _make_record("2026-07-05"),
                _make_record("2026-07-04"),
            ])
            overview = analyze.get_overview()
            assert overview["study_streak"] == 3


# ── build_summary 追加维度 ──────────────────────────

class TestBuildSummaryExtra:
    def test_summary_writes_to_file(self, temp_data):
        """build_summary 写入的文件能被读取"""
        storage.save_all([_make_record("2026-07-03")])
        summary = analyze.build_summary()
        assert analyze.SUMMARY_FILE.exists()
        reloaded = json.loads(analyze.SUMMARY_FILE.read_text(encoding="utf-8"))
        assert reloaded["generated_at"] == summary["generated_at"]

    def test_summary_contains_weekly_data(self, temp_data):
        with freeze_time("2026-07-07"):  # 记录日期当天，新边界 cap=today+1
            storage.save_all([
                _make_record("2026-07-07", duration_hours=3.0),  # 本周
                _make_record("2026-07-03", duration_hours=2.0),  # 上周
            ])
            summary = analyze.build_summary()
            assert summary["weekly"]["this_week"]["total_hours"] == 3.0
            assert summary["weekly"]["last_week"]["total_hours"] == 2.0


# ── summarize_records 第三轮 ────────────────────────

class TestSummarizeRecordsTertiary:
    def test_all_null_hours(self):
        """所有 duration_hours 均为 null → total_hours=0, avg=0"""
        records = [
            _make_record("2026-07-01", duration_hours=None),
            _make_record("2026-07-02", duration_hours=None),
        ]
        result = analyze.summarize_records(records, "test")
        assert result["total_hours"] == 0
        assert result["days_with_recorded_hours"] == 0
        assert result["avg_hours_per_study_day"] == 0


# ── _calc_streak 第三轮 ─────────────────────────────

class TestCalcStreakTertiary:
    def test_invalid_date_format(self):
        """日期格式不合法 → except 跳过，不打断"""
        records = [
            _make_record("2026-07-03"),
            {"type": "study", "date": "not-a-date", "duration_hours": 2.0},
            _make_record("2026-07-02"),
        ]
        assert analyze._calc_streak(records) == 2  # 坏记录被跳过，7/3→7/2 连续

    def test_out_of_order_records(self):
        """记录乱序（旧在前新在后）→ 仍然正确计算"""
        records = [
            _make_record("2026-07-03"),
            _make_record("2026-07-01"),  # 旧的在前
            _make_record("2026-07-06"),  # 最新的在最后
        ]
        # 函数从列表头开始遍历，所以第一个是 7/3 设为 prev，7/1 间隔>1→break
        assert analyze._calc_streak(records) == 1


# ── get_weekly 边界 ─────────────────────────────────

class TestGetWeeklyEdge:
    def test_empty_data(self, temp_data):
        with freeze_time("2026-07-06"):
            result = analyze.get_weekly()
            assert result["this_week"]["total_hours"] == 0
            assert result["last_week"]["total_hours"] == 0

    def test_only_this_week(self, temp_data):
        with freeze_time("2026-07-08"):  # 记录日期当天
            storage.save_all([
                _make_record("2026-07-08", duration_hours=3.0),
            ])
            result = analyze.get_weekly()
            assert result["this_week"]["total_hours"] == 3.0
            assert result["last_week"]["total_hours"] == 0


# ── get_monthly 边界 ────────────────────────────────

class TestGetMonthlyEdge:
    def test_empty_data(self, temp_data):
        with freeze_time("2026-07-15"):
            result = analyze.get_monthly()
            assert result["this_month"]["total_hours"] == 0
            assert result["last_month"]["total_hours"] == 0

    def test_cross_month_boundary(self, temp_data):
        """today+1 跨月（如 1/31 → 2/1）不应报错"""
        with freeze_time("2026-01-31"):
            storage.save_all([_make_record("2026-01-31", duration_hours=2.0)])
            result = analyze.get_monthly()
            assert result["this_month"]["total_hours"] == 2.0


# ── get_trends 边界 ─────────────────────────────────

class TestGetTrendsEdge:
    def test_some_weeks_have_data(self, temp_data):
        """部分周有数据，部分周无数据"""
        with freeze_time("2026-07-06"):
            storage.save_all([
                _make_record("2026-07-05", duration_hours=1.0),  # 上周
                # 上两周缺
                _make_record("2026-06-18", duration_hours=3.0),  # 上三周
                # 上四周缺
            ])
            result = analyze.get_trends()
            assert result["weekly_trend"][0]["total_hours"] == 1.0
            assert result["weekly_trend"][1]["total_hours"] == 0
            assert result["weekly_trend"][2]["total_hours"] == 3.0
            assert result["weekly_trend"][3]["total_hours"] == 0


# ── CLI 集成 ─────────────────────────────────────────

class TestCLI:
    def test_status_default(self, temp_data, capsys):
        from study_trace.__main__ import main

        main(["overview"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "total_records" in data
        assert "latest" in data
        assert "study_streak" in data

    def test_weekly_command(self, temp_data, capsys):
        from study_trace.__main__ import main

        main(["weekly"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "this_week" in data
        assert "last_week" in data

    def test_monthly_command(self, temp_data, capsys):
        from study_trace.__main__ import main

        main(["monthly"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "this_month" in data
        assert "last_month" in data

    def test_trends_command(self, temp_data, capsys):
        from study_trace.__main__ import main

        main(["trends"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "weekly_trend" in data

    def test_summary_command(self, temp_data, capsys):
        from study_trace.__main__ import main

        main(["summary"])
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert "generated_at" in data
        assert "all_records" in data

    def test_unknown_command_exits(self, temp_data, capsys):
        from study_trace.__main__ import main

        with pytest.raises(SystemExit):
            main(["bogus"])
        captured = capsys.readouterr()
        assert "invalid choice" in captured.err
