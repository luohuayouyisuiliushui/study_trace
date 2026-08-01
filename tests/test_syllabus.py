"""测试 study_trace.syllabus 模块"""
import datetime
import copy
from unittest.mock import patch

import pytest

from study_trace import syllabus


# ── 测试用计划数据 ───────────────────────────────────

SAMPLE_PLAN = {
    "id": "plan-001",
    "name": "阶段2：Linux 网络编程核心",
    "createdAt": 1783312163175,
    "updatedAt": 1783339811066,
    "phases": [{"id": "phase-1", "name": "基础篇", "order": 0}],
    "topics": [
        {
            "id": "topic-001",
            "title": "Socket 编程基础",
            "phaseId": "phase-1",
            "level": 1,
            "parentId": None,
            "order": 0,
            "detailAvailable": True,
            "studied": True,
            "timeSpentSeconds": 3155,
            "lastAccessed": 1783312348102,
            "weakPoints": [],
            "prerequisites": [],
            "relatedTopics": [],
            "timeLog": [
                {"date": "2026-07-10", "seconds": 2000},
                {"date": "2026-07-11", "seconds": 1155},
            ],
            "answeredExercises": 2,
            "correctExercises": 1,
            "incorrectExercises": 1,
        },
        {
            "id": "topic-002",
            "title": "多进程并发模型",
            "phaseId": "phase-1",
            "level": 2,
            "parentId": "topic-001",
            "order": 1,
            "detailAvailable": False,
            "studied": False,
            "timeSpentSeconds": 0,
            "lastAccessed": None,
            "weakPoints": [],
            "prerequisites": [],
            "relatedTopics": [],
            "timeLog": [],
            "answeredExercises": 0,
            "correctExercises": 0,
            "incorrectExercises": 0,
        },
        {
            "id": "topic-003",
            "title": "TCP 服务端与客户端创建流程",
            "phaseId": "phase-1",
            "level": 2,
            "parentId": "topic-001",
            "order": 2,
            "detailAvailable": False,
            "studied": False,
            "timeSpentSeconds": 0,
            "lastAccessed": None,
            "weakPoints": ["waitpid 不熟"],
            "prerequisites": [],
            "relatedTopics": [],
            "timeLog": [],
            "answeredExercises": 0,
            "correctExercises": 0,
            "incorrectExercises": 0,
        },
    ],
    "answeredExercises": 2,
    "correctExercises": 1,
    "incorrectExercises": 1,
}

SAMPLE_PLAN_EMPTY = {
    "id": "plan-empty",
    "name": "空计划",
    "topics": [],
}

SAMPLE_TEST_PLAN = {
    "id": "plan-test",
    "name": "engine-test-plan",
    "topics": [{"id": "t1", "title": "A"}],
}

# 第二个真实计划
SAMPLE_PLAN2 = {
    "id": "plan-002",
    "name": "嵌入式迁移：PC→ARM知识体系",
    "topics": [
        {"id": "t2-1", "title": "交叉编译基础", "level": 1, "parentId": None,
         "studied": False, "weakPoints": [], "timeSpentSeconds": 0},
        {"id": "t2-2", "title": "Buildroot", "level": 2, "parentId": "t2-1",
         "studied": False, "weakPoints": [], "timeSpentSeconds": 0},
    ],
    "answeredExercises": 0,
    "correctExercises": 0,
    "incorrectExercises": 0,
}


# ── fixture ────────────────────────────────────────────

@pytest.fixture
def temp_plans_dir(monkeypatch):
    """用内存中的 integration API 替代 study-assistant Server。"""
    plans = {}

    def request(method, path, payload=None):
        if method == "GET" and path == "/study-trace/plans":
            return {
                "contractVersion": syllabus.STUDY_TRACE_THEORY_CONTRACT_VERSION,
                "plans": [copy.deepcopy(plan) for plan in plans.values()],
            }
        if method == "GET" and path.startswith("/study-trace/plans/"):
            plan_id = path.rsplit("/", 1)[-1]
            if plan_id not in plans:
                raise syllabus.AssistantWriteError("missing", status_code=404)
            return {
                "contractVersion": syllabus.STUDY_TRACE_THEORY_CONTRACT_VERSION,
                "plan": copy.deepcopy(plans[plan_id]),
            }
        return {}

    monkeypatch.setattr(syllabus, "_request_assistant_json", request)
    syllabus.clear_plans_cache()
    yield plans
    syllabus.clear_plans_cache()


def _write_plan(plans: dict, plan: dict):
    plans[plan["id"]] = copy.deepcopy(plan)


# ── _is_real_plan ─────────────────────────────────────

class TestIsRealPlan:
    def test_real_plan(self):
        assert syllabus._is_real_plan(SAMPLE_PLAN) is True

    def test_empty_name(self):
        assert syllabus._is_real_plan({"name": "", "topics": [{}]}) is False

    def test_no_topics(self):
        assert syllabus._is_real_plan({"name": "real", "topics": []}) is False

    def test_skips_test_plan_name(self):
        for name in ["engine-test-plan", "reopen-test", "pre-test"]:
            assert syllabus._is_real_plan({"name": name, "topics": [{"id": "x"}]}) is False


# ── load_all_plans ─────────────────────────────────────

class TestLoadAllPlans:
    def test_server_unavailable_degrades_to_empty(self, monkeypatch):
        monkeypatch.setattr(
            syllabus,
            "_request_assistant_json",
            lambda *args, **kwargs: (_ for _ in ()).throw(syllabus.AssistantWriteError("offline")),
        )
        syllabus.clear_plans_cache()
        assert syllabus.load_all_plans() == []

    def test_loads_real_plans_only(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        _write_plan(temp_plans_dir, SAMPLE_PLAN2)
        _write_plan(temp_plans_dir, SAMPLE_TEST_PLAN)  # should be filtered
        plans = syllabus.load_all_plans()
        assert len(plans) == 2
        names = {p["name"] for p in plans}
        assert "阶段2：Linux 网络编程核心" in names
        assert "Engine-test-plan" not in {p["name"] for p in plans}

    def test_uses_process_cache(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        assert len(syllabus.load_all_plans()) == 1
        temp_plans_dir.clear()
        assert len(syllabus.load_all_plans()) == 1

    def test_handles_invalid_payload(self, monkeypatch):
        monkeypatch.setattr(
            syllabus,
            "_request_assistant_json",
            lambda *args: {"contractVersion": syllabus.STUDY_TRACE_THEORY_CONTRACT_VERSION, "plans": "bad"},
        )
        syllabus.clear_plans_cache()
        assert syllabus.load_all_plans() == []

    @pytest.mark.parametrize("version", [None, "study-trace-theory-v0"])
    def test_rejects_missing_or_unknown_contract_before_consuming_plans(self, version, monkeypatch):
        normalized = []
        monkeypatch.setattr(syllabus, "_normalize_plan", lambda plan: normalized.append(plan) or plan)
        payload = {"plans": [SAMPLE_PLAN]}
        if version is not None:
            payload["contractVersion"] = version

        with pytest.raises(syllabus.AssistantWriteError, match="合同版本"):
            syllabus._plans_from_payload(payload)

        assert normalized == []


# ── load_plan ──────────────────────────────────────────

class TestLoadPlan:
    def test_loads_by_id(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        plan = syllabus.load_plan("plan-001")
        assert plan is not None
        assert plan["name"] == "阶段2：Linux 网络编程核心"

    def test_not_found(self, temp_plans_dir):
        assert syllabus.load_plan("nonexistent") is None

    def test_rejects_missing_contract_before_consuming_plan(self, monkeypatch):
        normalized = []
        monkeypatch.setattr(syllabus, "_normalize_plan", lambda plan: normalized.append(plan) or plan)

        with pytest.raises(syllabus.AssistantWriteError, match="合同版本"):
            syllabus._plan_from_payload({"plan": SAMPLE_PLAN})

        assert normalized == []


class TestVerifyTheoryReferences:
    def test_reports_missing_topic_ids_without_title_fallback(self):
        catalog = {
            "tasks": [{
                "theory": [{"topic_id": "required-id", "title": "同名主题"}],
            }],
        }
        plan = {"topics": [{"id": "different-id", "title": "同名主题"}]}

        assert syllabus.verify_theory_references(catalog, plan) == ["required-id"]


# ── _make_keywords ─────────────────────────────────────

class TestMakeKeywords:
    def test_english_words(self):
        kw = syllabus._make_keywords("hello world TCP")
        assert "hello" in kw
        assert "tcp" in kw

    def test_chinese_bigrams(self):
        kw = syllabus._make_keywords("多进程并发")
        assert "多进" in kw
        assert "进程" in kw
        assert "程并" in kw
        assert "并发" in kw

    def test_mixed(self):
        kw = syllabus._make_keywords("复习socket基础")
        assert "socket" in kw
        assert "复习" in kw or "习s" not in kw  # "复习" 是2字, bigram
        assert "习s" not in kw  # 中英文交界不产生 bigram

    def test_empty(self):
        assert syllabus._make_keywords("") == set()
        assert syllabus._make_keywords("   ") == set()


# ── match_topic ────────────────────────────────────────

class TestMatchTopic:
    def test_exact_match(self):
        result = syllabus.match_topic("多进程并发模型", [SAMPLE_PLAN])
        assert result is not None
        assert result["topic_title"] == "多进程并发模型"
        assert result["score"] == 1.0

    def test_fuzzy_match(self):
        result = syllabus.match_topic("今天学了socket编程", [SAMPLE_PLAN])
        assert result is not None
        assert result["score"] >= 0.15

    def test_no_match(self):
        result = syllabus.match_topic("今天天气真好", [SAMPLE_PLAN])
        assert result is None

    def test_empty_content(self):
        assert syllabus.match_topic("", [SAMPLE_PLAN]) is None
        assert syllabus.match_topic(None, [SAMPLE_PLAN]) is None

    def test_short_strings(self):
        for s in ["T", "TC", "套", "接", "字", "a", "ab"]:
            assert syllabus.match_topic(s, [SAMPLE_PLAN]) is None, f"'{s}' should not match"

    def test_no_plans(self):
        assert syllabus.match_topic("socket", []) is None


# ── get_plan_summary ───────────────────────────────────

class TestGetPlanSummary:
    def test_counts_correctly(self):
        summary = syllabus.get_plan_summary(SAMPLE_PLAN)
        assert summary["total_topics"] == 3
        assert summary["studied_topics"] == 1
        assert summary["study_progress_pct"] == pytest.approx(33.3, 0.1)

    def test_empty_plan(self):
        summary = syllabus.get_plan_summary(SAMPLE_PLAN_EMPTY)
        assert summary["total_topics"] == 0
        assert summary["study_progress_pct"] == 0


# ── mark_topic_done ────────────────────────────────────

class TestMarkTopicDone:
    def test_marks_done_through_server_api(self, temp_plans_dir, monkeypatch):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        calls = []
        monkeypatch.setattr(syllabus, "_find_topic", lambda *_: {"studied": False})
        monkeypatch.setattr(
            syllabus,
            "_request_assistant_json",
            lambda method, path, payload: calls.append((method, path, payload)) or {},
        )
        result = syllabus.mark_topic_done("plan-001", "topic-002")
        assert result is True
        assert calls == [("PUT", "/learn/plans/plan-001/topics/topic-002", {"done": True})]

    def test_already_done(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        result = syllabus.mark_topic_done("plan-001", "topic-001")
        assert result is False  # already done

    def test_not_found(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        result = syllabus.mark_topic_done("plan-001", "nonexistent")
        assert result is False


# ── add_weak_point ─────────────────────────────────────

class TestAddWeakPoint:
    def test_adds_point_through_server_api(self, temp_plans_dir, monkeypatch):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        calls = []
        monkeypatch.setattr(syllabus, "_find_topic", lambda *_: {"weakPoints": []})
        monkeypatch.setattr(
            syllabus,
            "_request_assistant_json",
            lambda method, path, payload: calls.append((method, path, payload)) or {"changed": True},
        )
        result = syllabus.add_weak_point("plan-001", "topic-002", "fork 不熟")
        assert result is True
        assert calls == [(
            "POST",
            "/learn/plans/plan-001/topics/topic-002/weak-points",
            {"point": "fork 不熟"},
        )]

    def test_duplicate_not_added(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        result = syllabus.add_weak_point("plan-001", "topic-003", "waitpid 不熟")
        assert result is False  # no duplicates

    def test_empty_point(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        result = syllabus.add_weak_point("plan-001", "topic-002", "")
        assert result is False

    def test_surfaces_server_not_found_for_an_existing_local_topic(self, temp_plans_dir, monkeypatch):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        monkeypatch.setattr(syllabus, "_find_topic", lambda *_: {"weakPoints": []})

        def not_found(*_args, **_kwargs):
            raise syllabus.AssistantWriteError("missing on server", status_code=404)

        monkeypatch.setattr(syllabus, "_request_assistant_json", not_found)
        with pytest.raises(syllabus.AssistantWriteError, match="missing on server"):
            syllabus.add_weak_point("plan-001", "topic-002", "fork 不熟")


# ── update_time_spent ──────────────────────────────────

class TestUpdateTimeSpent:
    def test_adds_time_through_server_api(self, temp_plans_dir, monkeypatch):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        calls = []
        monkeypatch.setattr(syllabus, "_find_topic", lambda *_: {"studied": False})
        monkeypatch.setattr(
            syllabus,
            "_request_assistant_json",
            lambda method, path, payload: calls.append((method, path, payload)) or {},
        )
        result = syllabus.update_time_spent("plan-001", "topic-002", 3600)
        assert result is True
        assert calls == [(
            "POST",
            "/learn/plans/plan-001/topics/topic-002/time",
            {"seconds": 3600},
        )]

    def test_zero_time(self, temp_plans_dir):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        result = syllabus.update_time_spent("plan-001", "topic-002", 0)
        assert result is False

    def test_server_unavailable_is_not_reported_as_success(self, temp_plans_dir, monkeypatch):
        _write_plan(temp_plans_dir, SAMPLE_PLAN)
        monkeypatch.setattr(syllabus, "_find_topic", lambda *_: {"studied": False})
        monkeypatch.setattr(
            syllabus,
            "_request_assistant_json",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                syllabus.AssistantWriteError("offline")
            ),
        )
        with pytest.raises(syllabus.AssistantWriteError, match="offline"):
            syllabus.update_time_spent("plan-001", "topic-002", 60)


# ── format_syllabus ────────────────────────────────────

class TestFormatSyllabus:
    def test_output_contains_plan_name(self):
        output = syllabus.format_syllabus([SAMPLE_PLAN, SAMPLE_PLAN2])
        assert "阶段2：Linux 网络编程核心" in output
        assert "嵌入式迁移" in output
        assert "Socket 编程基础" in output

    def test_empty_plans(self):
        output = syllabus.format_syllabus([])
        assert "未找到学习计划" in output

    def test_shows_matched(self):
        matched = {
            "plan_name": "阶段2：Linux 网络编程核心",
            "plan_id": "plan-001",
            "topic_id": "topic-002",
            "topic_title": "多进程并发模型",
            "topic_studied": False,
        }
        output = syllabus.format_syllabus([SAMPLE_PLAN], matched=matched)
        assert "当前" in output
        assert "多进程并发模型" in output

    def test_shows_phase_grouping(self):
        output = syllabus.format_syllabus([SAMPLE_PLAN])
        assert "基础篇" in output

    def test_shows_time_per_topic(self):
        output = syllabus.format_syllabus([SAMPLE_PLAN])
        assert "[52min]" in output  # topic-001 timeSpentSeconds=3155s ≈ 52min

    def test_shows_exercise_stats(self):
        output = syllabus.format_syllabus([SAMPLE_PLAN])
        assert "📝1/2" in output  # topic-001: 1 correct out of 2

    def test_shows_weak_points(self):
        output = syllabus.format_syllabus([SAMPLE_PLAN])
        assert "⚠️1薄弱" in output  # topic-003 has 1 weakPoint


# ── get_today_assistant_time ───────────────────────────

class TestGetTodayAssistantTime:
    def test_returns_today_entries(self, temp_plans_dir):
        today_str = datetime.date.today().isoformat()
        plan = {
            "id": "p1", "name": "Test",
            "topics": [
                {"id": "t1", "title": "Topic A", "timeLog": [
                    {"date": today_str, "seconds": 300},
                    {"date": "2026-01-01", "seconds": 999},  # old, should be excluded
                ]},
                {"id": "t2", "title": "Topic B", "timeLog": [
                    {"date": today_str, "seconds": 120},
                ]},
            ],
        }
        _write_plan(temp_plans_dir, plan)
        result = syllabus.get_today_assistant_time()
        assert result["seconds"] == 420
        assert result["hours"] == pytest.approx(0.12, 0.01)
        assert len(result["topics"]) == 2
        titles = {t["topic_title"] for t in result["topics"]}
        assert "Topic A" in titles
        assert "Topic B" in titles

    def test_no_today_entries(self, temp_plans_dir):
        plan = {
            "id": "p1", "name": "Test",
            "topics": [
                {"id": "t1", "title": "Old", "timeLog": [
                    {"date": "2020-01-01", "seconds": 100},
                ]},
            ],
        }
        _write_plan(temp_plans_dir, plan)
        result = syllabus.get_today_assistant_time()
        assert result["seconds"] == 0
        assert result["topics"] == []

    def test_empty_plans(self, temp_plans_dir):
        result = syllabus.get_today_assistant_time([])
        assert result["seconds"] == 0


# ── get_plan_summary with phases ──────────────────────

class TestGetPlanSummaryPhases:
    def test_phase_progress(self):
        summary = syllabus.get_plan_summary(SAMPLE_PLAN)
        assert "phase_progress" in summary
        pp = summary["phase_progress"]
        assert len(pp) == 1
        assert pp[0]["phase_name"] == "基础篇"
        assert pp[0]["total"] == 3
        assert pp[0]["studied"] == 1
        assert pp[0]["pct"] == pytest.approx(33.3, 0.1)

    def test_total_hours(self):
        summary = syllabus.get_plan_summary(SAMPLE_PLAN)
        assert summary["total_hours"] == pytest.approx(0.9, 0.1)  # 3155s ≈ 0.9h

    def test_exercise_stats_in_summary(self):
        summary = syllabus.get_plan_summary(SAMPLE_PLAN)
        assert summary["exercise_total"] == 2
        assert summary["exercise_correct"] == 1
        assert summary["exercise_rate"] == 50.0


# ── get_exercise_stats ────────────────────────────────

class TestGetExerciseStats:
    def test_counts_across_plans(self, temp_plans_dir):
        plan1 = {
            "id": "p1", "name": "Plan A",
            "topics": [{"id": "t1"}],
            "answeredExercises": 2,
            "correctExercises": 1,
            "incorrectExercises": 1,
        }
        plan2 = {
            "id": "p2", "name": "Plan B",
            "topics": [{"id": "t2"}],
            "answeredExercises": 1,
            "correctExercises": 1,
            "incorrectExercises": 0,
        }
        _write_plan(temp_plans_dir, plan1)
        _write_plan(temp_plans_dir, plan2)
        result = syllabus.get_exercise_stats()
        assert result["total"] == 3
        assert result["correct"] == 2
        assert result["rate"] == pytest.approx(66.7, 0.1)
        assert "Plan A" in result["by_plan"]
        assert "Plan B" in result["by_plan"]

    def test_no_exercises(self, temp_plans_dir):
        plan = {
            "id": "p1", "name": "Empty", "topics": [{"id": "t1"}],
            "answeredExercises": 0, "correctExercises": 0, "incorrectExercises": 0,
        }
        _write_plan(temp_plans_dir, plan)
        result = syllabus.get_exercise_stats()
        assert result["total"] == 0
        assert result["rate"] == 0.0


# ── get_time_log_stats ────────────────────────────────

class TestGetTimeLogStats:
    def test_aggregates_daily(self, temp_plans_dir):
        plan = {
            "id": "p1", "name": "Test",
            "topics": [
                {"id": "t1", "title": "A", "timeSpentSeconds": 100, "timeLog": [
                    {"date": "2026-07-10", "seconds": 60},
                    {"date": "2026-07-11", "seconds": 40},
                ]},
                {"id": "t2", "title": "B", "timeSpentSeconds": 200, "timeLog": [
                    {"date": "2026-07-11", "seconds": 200},
                ]},
            ],
        }
        _write_plan(temp_plans_dir, plan)
        result = syllabus.get_time_log_stats()
        assert result["total_seconds"] == 300
        assert result["daily"]["2026-07-10"] == 60
        assert result["daily"]["2026-07-11"] == 240
