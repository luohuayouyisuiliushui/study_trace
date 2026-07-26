"""对话式每日记录的公共行为测试。"""

import datetime

import pytest

from study_trace import storage
from study_trace.__main__ import _parse_checkin_terminal_value, main
from study_trace.dialogue import (
    ConfirmationRequired,
    DialogueCheckin,
    DialogueCheckinError,
    IncompleteCheckin,
)


def _complete_study(**overrides):
    assistant_hours = overrides.pop("assistant_hours", None)
    answers = {
        "type": "study",
        "record_date": datetime.date.today().isoformat(),
        "content": "用 gdb 定位 heap buffer overflow",
        "duration_hours": 1.5,
        "stuck_point": "无",
        "status_green": "无",
    }
    answers.update(overrides)
    return DialogueCheckin(answers=answers, assistant_hours=assistant_hours)


class TestDialogueCheckin:
    def test_type_must_be_answered_before_other_facts(self):
        checkin = DialogueCheckin()

        with pytest.raises(DialogueCheckinError, match="先明确回答 type"):
            checkin.answer("content", "不能跳过记录类型")

    def test_rest_checkin_rejects_study_only_fields(self):
        checkin = DialogueCheckin(answers={"type": "rest"})

        with pytest.raises(DialogueCheckinError, match="不适用于 rest"):
            checkin.answer("content", "不应静默丢弃")

    def test_study_flow_asks_for_explicit_core_facts(self):
        checkin = DialogueCheckin()
        assert [question.key for question in checkin.questions()] == ["type"]

        checkin.answer("type", "study")
        keys = [question.key for question in checkin.questions()]

        assert "content" in keys
        assert "record_date" in keys
        assert "duration_hours" in keys
        assert "stuck_point" in keys
        assert "status_green" in keys
        assert checkin.missing_required() == [
            "record_date",
            "content",
            "duration_hours",
            "stuck_point",
            "status_green",
        ]

    def test_draft_keeps_unanswered_optional_fields_unrecorded(self):
        draft = _complete_study(duration_hours=None).build_draft()

        assert draft == {
            "type": "study",
            "date": datetime.date.today().isoformat(),
            "content": "用 gdb 定位 heap buffer overflow",
            "duration_hours": None,
            "stuck_point": "无",
            "status_green": "无",
        }
        assert "status" not in draft
        assert "mastery" not in draft
        assert "next_start" not in draft

    def test_draft_keeps_explicit_task_mode_and_support_level(self):
        draft = _complete_study(
            task_mode="挑战",
            support_level="独立",
        ).build_draft()

        assert draft["task_mode"] == "挑战"
        assert draft["support_level"] == "独立"

    def test_draft_keeps_explicit_calibration_fields(self):
        draft = _complete_study(
            v7_task_ref="phase-2/wk-05",
            estimate_minutes=90,
            must_status="partial",
            variance_reason="独立排查超出预估",
        ).build_draft()

        assert draft["v7_task_ref"] == "phase-2/wk-05"
        assert draft["estimate_minutes"] == 90
        assert draft["must_status"] == "partial"
        assert draft["variance_reason"] == "独立排查超出预估"

    def test_calibration_fields_validate_explicit_answers(self):
        checkin = _complete_study()

        with pytest.raises(DialogueCheckinError, match="estimate_minutes"):
            checkin.answer("estimate_minutes", 1.5)
        with pytest.raises(DialogueCheckinError, match="must_status"):
            checkin.answer("must_status", "unknown")

    def test_task_mode_and_support_level_validate_explicit_answers(self):
        checkin = _complete_study()

        checkin.answer("task_mode", "挑战")
        checkin.answer("support_level", "查文档")

        assert checkin.build_draft()["task_mode"] == "挑战"
        assert checkin.build_draft()["support_level"] == "查文档"
        with pytest.raises(DialogueCheckinError, match="task_mode"):
            checkin.answer("task_mode", "随便")
        with pytest.raises(DialogueCheckinError, match="support_level"):
            checkin.answer("support_level", "未知方式")

    def test_draft_refuses_to_fill_missing_core_facts(self):
        checkin = DialogueCheckin(
            answers={"type": "study", "content": "只说了学习内容"}
        )

        with pytest.raises(IncompleteCheckin, match="record_date.*duration_hours.*stuck_point"):
            checkin.build_draft()

    def test_assistant_time_requires_user_to_state_overlap_relation(self):
        checkin = DialogueCheckin(
            answers={
                "type": "study",
                "record_date": datetime.date.today().isoformat(),
                "content": "阅读 epoll 文档",
                "duration_hours": 1.0,
                "stuck_point": "无",
                "status_green": "无",
            },
            assistant_hours=1.5,
        )

        assert "assistant_time_relation" in [
            question.key for question in checkin.questions()
        ]
        assert checkin.missing_required() == ["assistant_time_relation"]

        checkin.answer("assistant_time_relation", "unknown")
        review = checkin.review()
        assert review["ready"] is True
        assert review["record"]["assistant_time_relation"] == "unknown"
        assert any("可能重叠，未合计" in warning for warning in review["warnings"])

    def test_batch_answers_do_not_depend_on_mapping_order(self):
        answers = {
            "type": "study",
            "assistant_time_relation": "same",
            "record_date": datetime.date.today().isoformat(),
            "content": "阅读 epoll 文档",
            "duration_hours": 1.0,
            "stuck_point": "无",
            "status_green": "无",
        }

        checkin = DialogueCheckin(answers=answers, assistant_hours=1.5)

        assert checkin.review()["ready"] is True
        assert checkin.build_draft()["assistant_time_relation"] == "same"

    def test_save_requires_explicit_confirmation(self, monkeypatch):
        checkin = _complete_study()

        with pytest.raises(ConfirmationRequired):
            checkin.save(confirmed=False)
        assert storage.load_all() == []

        checkin.save(confirmed=True)
        records = storage.load_all()
        assert len(records) == 1
        assert records[0]["content"] == "用 gdb 定位 heap buffer overflow"

    def test_backfill_keeps_the_explicit_date_and_syncs_that_record(self, monkeypatch):
        sync_calls = []
        monkeypatch.setattr(storage, "_sync_status_md", sync_calls.append)
        checkin = _complete_study(record_date="2026-07-01")

        checkin.save(confirmed=True)

        record = storage.load_all()[0]
        assert record["date"] == "2026-07-01"
        assert record["weekday"] == "周三"
        assert len(sync_calls) == 1
        assert sync_calls[0]["date"] == "2026-07-01"

    def test_backfill_does_not_ask_about_today_assistant_time(self):
        checkin = _complete_study(
            record_date="2026-07-01",
            assistant_hours=1.5,
        )

        assert "assistant_time_relation" not in [
            question.key for question in checkin.questions()
        ]
        assert checkin.review()["ready"] is True

    def test_review_warns_that_a_same_day_record_will_be_added(self, monkeypatch):
        monkeypatch.setattr(storage, "_sync_status_md", lambda record: None)
        storage.add_record({"type": "rest", "rest_reason": "已有记录"})

        review = _complete_study().review()

        assert any("本次确认会新增一条" in warning for warning in review["warnings"])


class TestDialogueCli:
    def test_questions_command_exposes_the_same_study_schema(self, capsys):
        main(
            [
                "checkin",
                "--questions",
                "--type",
                "study",
                "--record-date",
                datetime.date.today().isoformat(),
                "--assistant-hours",
                "1.5",
            ]
        )

        import json

        questions = json.loads(capsys.readouterr().out)
        keys = [question["key"] for question in questions]
        assert "record_date" not in keys
        assert "content" in keys
        assert "duration_hours" in keys
        assert "stuck_point" in keys
        assert "status_green" in keys
        assert "assistant_time_relation" in keys
        assert "v7_task_ref" in keys
        assert "estimate_minutes" in keys
        assert "must_status" in keys
        assert "variance_reason" in keys
        assert "task_mode" in keys
        assert "support_level" in keys
        assert keys.index("duration_hours") < keys.index("assistant_time_relation")

    def test_terminal_parser_handles_calibration_values(self):
        assert _parse_checkin_terminal_value("estimate_minutes", "90分钟") == 90
        assert _parse_checkin_terminal_value("estimate_minutes", "事后估算") is None
        assert _parse_checkin_terminal_value("must_status", "部分完成") == "partial"
        assert _parse_checkin_terminal_value("must_status", "无") is None

    def test_interactive_command_saves_only_after_the_exact_confirmation(
        self, monkeypatch, capsys
    ):
        import study_trace.__main__ as cli

        monkeypatch.setattr(cli, "_get_today_assistant_hours", lambda: None)
        responses = iter([
            "学习",
            "今天",
            "用 gdb 复现堆越界",
            "1.5",
            "无",
            "无",
            "确认保存",
        ])
        monkeypatch.setattr("builtins.input", lambda _prompt: next(responses))

        main(["checkin"])

        records = storage.load_all()
        assert len(records) == 1
        assert records[0]["content"] == "用 gdb 复现堆越界"
        assert "已保存对话式记录" in capsys.readouterr().out

    def test_interactive_command_discards_a_nonmatching_confirmation(
        self, monkeypatch, capsys
    ):
        import study_trace.__main__ as cli

        monkeypatch.setattr(cli, "_get_today_assistant_hours", lambda: None)
        responses = iter([
            "休息",
            "今天",
            "确认",
        ])
        monkeypatch.setattr("builtins.input", lambda _prompt: next(responses))

        main(["checkin"])

        assert storage.load_all() == []
        assert "草稿未保存" in capsys.readouterr().out

    def test_interactive_command_reasks_for_an_explicit_duration(
        self, monkeypatch, capsys
    ):
        import study_trace.__main__ as cli

        monkeypatch.setattr(cli, "_get_today_assistant_hours", lambda: None)
        responses = iter([
            "学习",
            "今天",
            "复现崩溃",
            "",
            "1",
            "无",
            "无",
            "取消",
        ])
        monkeypatch.setattr("builtins.input", lambda _prompt: next(responses))

        main(["checkin"])

        assert storage.load_all() == []
        assert "这项需要明确回答" in capsys.readouterr().out
