"""测试 study_trace.profile 模块"""
import json
import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from study_trace import profile


# ── 样本记录 ──────────────────────────────────────────

SAMPLE_RECORDS = [
    {
        "type": "study", "date": "2026-07-06", "weekday": "周一",
        "duration_hours": 1.0, "blocks": [4],
        "content": "复习socket基础", "category": "理论",
        "stuck_point": "无", "status": "一般",
        "mastery": 3, "material_type": "教材/文档",
        "action_type": "阅读", "sleep_hours": 6.0,
        "exercise_correct": None, "exercise_total": None,
    },
    {
        "type": "study", "date": "2026-07-05", "weekday": "周日",
        "duration_hours": 5.5, "blocks": [2, 3, 4, 5, 6],
        "content": "多进程并发回射TCP", "category": "理论",
        "stuck_point": "无", "status": "一般",
        "mastery": None, "material_type": None,
        "action_type": None, "sleep_hours": None,
        "exercise_correct": None, "exercise_total": None,
    },
    {
        "type": "study", "date": "2026-07-03", "weekday": "周五",
        "duration_hours": None, "blocks": [],
        "content": "学多进程", "category": "理论 + 编码",
        "stuck_point": "信号处理/僵进程 不熟", "status": "一般",
        "mastery": None, "material_type": None,
        "action_type": None, "sleep_hours": None,
        "exercise_correct": None, "exercise_total": None,
    },
    {
        "type": "rest", "date": "2026-07-04", "rest_reason": "休息",
    },
]


# ── fixture ────────────────────────────────────────────

@pytest.fixture
def temp_state(tmp_path: Path):
    """用临时目录替代 PROFILE_STATE_FILE"""
    old_file = profile.PROFILE_STATE_FILE
    profile.PROFILE_STATE_FILE = tmp_path / "profile-state.json"
    yield tmp_path
    profile.PROFILE_STATE_FILE = old_file


# ── 状态读写 ──────────────────────────────────────────

class TestStatePersistence:
    def test_load_default_state(self, temp_state):
        state = profile._load_state()
        assert "answered" in state
        assert "last_asked" in state
        assert state["answered"] == {}

    def test_save_and_load(self, temp_state):
        state = profile._load_state()
        state["answered"]["learning_goal"] = {"answer": "找实习", "date": "2026-07-06"}
        profile._save_state(state)
        loaded = profile._load_state()
        assert loaded["answered"]["learning_goal"]["answer"] == "找实习"

    def test_record_answer(self, temp_state):
        profile.record_answer("learning_goal", "3个月内掌握epoll")
        state = profile._load_state()
        assert "learning_goal" in state["answered"]
        assert state["answered"]["learning_goal"]["answer"] == "3个月内掌握epoll"
        assert state["ask_count"]["learning_goal"] == 1

    def test_mark_asked(self, temp_state):
        profile.mark_asked("interview_timeline")
        state = profile._load_state()
        assert "interview_timeline" in state["last_asked"]
        assert state["ask_count"]["interview_timeline"] == 1


# ── 缺口检测 ──────────────────────────────────────────

class TestDetectGaps:
    def test_all_gaps_detected_when_none_answered(self, temp_state):
        gaps = profile.detect_gaps(SAMPLE_RECORDS)
        all_ids = {g["dimension_id"] for g in gaps}
        expected = {"learning_goal", "daily_constraint", "learning_style_preference",
                     "motivation_pattern", "interview_timeline", "review_habit",
                     "weakness_cluster"}
        assert all_ids == expected

    def test_answered_gaps_excluded(self, temp_state):
        profile.record_answer("learning_goal", "找实习")
        gaps = profile.detect_gaps(SAMPLE_RECORDS)
        ids = {g["dimension_id"] for g in gaps}
        assert "learning_goal" not in ids

    def test_weakness_cluster_high_priority_with_stuck(self, temp_state):
        """有 >=2 个卡点记录时 weakness_cluster 优先级应提升至 8"""
        records_with_stuck = [
            {"type": "study", "date": "2026-07-01", "stuck_point": "fork 不熟"},
            {"type": "study", "date": "2026-07-02", "stuck_point": "fork 不熟"},
            {"type": "study", "date": "2026-07-03", "stuck_point": "信号处理"},
        ]
        gaps = profile.detect_gaps(records_with_stuck)
        for g in gaps:
            if g["dimension_id"] == "weakness_cluster":
                assert g["priority"] >= 8

    def test_returns_empty_when_all_answered(self, temp_state):
        for dim in profile.PROFILE_DIMENSIONS:
            profile.record_answer(dim["id"], "test answer")
        gaps = profile.detect_gaps(SAMPLE_RECORDS)
        assert gaps == []

    def test_respects_ask_limit(self, temp_state):
        """问过3次还没答，不再追问"""
        for _ in range(3):
            profile.mark_asked("learning_goal")
        gaps = profile.detect_gaps(SAMPLE_RECORDS)
        ids = {g["dimension_id"] for g in gaps}
        assert "learning_goal" not in ids


# ── 完整度 ────────────────────────────────────────────

class TestCalculateCompleteness:
    def test_zero_completeness(self, temp_state):
        info = profile.calculate_completeness([])
        assert info["completeness"] == 0.0

    def test_partial_completeness(self, temp_state):
        # 回答 1/7 维度, 3条记录(>=2), 无扩展字段
        profile.record_answer("learning_goal", "test")
        info = profile.calculate_completeness(SAMPLE_RECORDS)
        c = info["completeness"]
        assert 0 < c < 100

    def test_contains_dimension_details(self, temp_state):
        info = profile.calculate_completeness(SAMPLE_RECORDS)
        assert "dimensions" in info
        assert "learning_goal" in info["dimensions"]
        assert info["dimensions"]["learning_goal"]["answered"] is False

    def test_answered_dimension_shows(self, temp_state):
        profile.record_answer("learning_goal", "test")
        info = profile.calculate_completeness(SAMPLE_RECORDS)
        assert info["dimensions"]["learning_goal"]["answered"] is True


# ── 格式化输出 ──────────────────────────────────────

class TestFormatGaps:
    def test_no_gaps(self, temp_state):
        for dim in profile.PROFILE_DIMENSIONS:
            profile.record_answer(dim["id"], "test answer")
        output = profile.format_gaps([], records=SAMPLE_RECORDS)
        assert "完整" in output or "没有需要追问" in output

    def test_gaps_shown(self, temp_state):
        gaps = profile.detect_gaps(SAMPLE_RECORDS)
        output = profile.format_gaps(gaps, max_count=2, records=SAMPLE_RECORDS)
        assert "我想更了解你" in output or "画像完整度" in output
        assert "跳过" in output

    def test_max_count_respected(self, temp_state):
        gaps = profile.detect_gaps(SAMPLE_RECORDS)
        output = profile.format_gaps(gaps, max_count=2, records=SAMPLE_RECORDS)
        # 应该有 "还有 N 个" 字样
        assert "还有" in output


# ── PROFILE_DIMENSIONS 完整性 ─────────────────────────

class TestProfileDimensions:
    def test_all_dimensions_have_required_fields(self):
        for dim in profile.PROFILE_DIMENSIONS:
            assert "id" in dim
            assert "label" in dim
            assert "description" in dim
            assert "question" in dim

    def test_no_duplicate_ids(self):
        ids = [dim["id"] for dim in profile.PROFILE_DIMENSIONS]
        assert len(ids) == len(set(ids))
