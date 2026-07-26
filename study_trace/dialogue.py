"""对话式每日记录的事实收集与确认保存边界。

这个模块不解析自然语言，也不从历史记录或计划推测字段。聊天 agent
负责按 ``questions()`` 提问，再把用户明确回答的结构化值交给会话对象。
主记录只会在 ``save(confirmed=True)`` 后写入。
"""

from __future__ import annotations

from dataclasses import dataclass
import datetime
import math
from typing import Any, Mapping

from . import storage


class DialogueCheckinError(ValueError):
    """对话录入的数据或流程不满足约束。"""


class IncompleteCheckin(DialogueCheckinError):
    """尚未取得生成草稿所需的用户回答。"""

    def __init__(self, missing: list[str]):
        self.missing = tuple(missing)
        super().__init__("仍需确认: " + ", ".join(missing))


class ConfirmationRequired(DialogueCheckinError):
    """用户尚未明确确认保存草稿。"""

    def __init__(self):
        super().__init__("未收到明确确认，草稿不会写入学习记录")


@dataclass(frozen=True)
class DialogueQuestion:
    """供聊天 agent 或终端逐项展示的问题。"""

    key: str
    prompt: str
    required: bool = False
    choices: tuple[str, ...] = ()
    accepts_unrecorded: bool = False

    def as_dict(self) -> dict[str, Any]:
        """返回便于外部 agent 消费的稳定结构。"""
        return {
            "key": self.key,
            "prompt": self.prompt,
            "required": self.required,
            "choices": list(self.choices),
            "accepts_unrecorded": self.accepts_unrecorded,
        }


_TYPE_QUESTION = DialogueQuestion(
    key="type",
    prompt="今天要记录为学习还是休息？请明确回答“学习”或“休息”。",
    required=True,
    choices=("study", "rest"),
)

_RECORD_DATE_QUESTION = DialogueQuestion(
    key="record_date",
    prompt="这条记录对应哪一天？今天请明确回答“今天”；补记请给出 YYYY-MM-DD。",
    required=True,
)

_STUDY_QUESTIONS = (
    DialogueQuestion(
        key="content",
        prompt="你实际做了什么？只说已完成或实际发生的内容，不确定的部分不要补全。",
        required=True,
    ),
    DialogueQuestion(
        key="duration_hours",
        prompt="实际学习了多久（小时）？不知道可以明确说“未记录”，不会按计划或历史时长猜测。",
        required=True,
        accepts_unrecorded=True,
    ),
    DialogueQuestion(
        key="stuck_point",
        prompt="有没有卡点？没有请明确回答“无”；有的话写具体卡在哪里。",
        required=True,
    ),
    DialogueQuestion(
        key="status_green",
        prompt="有什么可验证的结果或证据吗？例如命令输出、测试通过或可运行行为；没有请明确回答“无”。",
        required=True,
    ),
    DialogueQuestion(
        key="v7_task_ref",
        prompt="这次对应的 v7 任务引用是什么？例如 phase-2/wk-05；不确定可跳过。",
    ),
    DialogueQuestion(
        key="estimate_minutes",
        prompt="开始前是否明确估过时？若有，请给出当时的预估分钟数；没有或只是事后估算请跳过。",
    ),
    DialogueQuestion(
        key="must_status",
        prompt="今天 Must 的结果是什么？可选：done、partial、deferred、blocked；没有明确 Must 可跳过。",
        choices=tuple(storage.MUST_STATUS_OPTIONS[:-1]),
    ),
    DialogueQuestion(
        key="variance_reason",
        prompt="实际与开始前预估有偏差的原因是什么？没有预估或不确定可跳过。",
    ),
    DialogueQuestion(
        key="status",
        prompt="学习过程的主观状态是什么？可选：流畅、一般、吃力、不想学；不确定可跳过。",
        choices=tuple(storage.STATUS_OPTIONS),
    ),
    DialogueQuestion(
        key="next_start",
        prompt="下一次准备从哪里开始？不确定可跳过。",
    ),
    DialogueQuestion(
        key="category",
        prompt="这次属于哪些类别？可选：理论、编码、刷题、复习、项目、面试准备；不确定可跳过。",
        choices=tuple(storage.CATEGORY_OPTIONS),
    ),
    DialogueQuestion(
        key="blocks",
        prompt="用了哪些学习块编号？不记录可跳过，不能由时长反推学习块。",
    ),
    DialogueQuestion(
        key="mastery",
        prompt="自评掌握度 1-5 是多少？不确定可跳过。",
        choices=("1", "2", "3", "4", "5"),
    ),
    DialogueQuestion(
        key="material_type",
        prompt="用了哪些学习材料？不确定可跳过。",
        choices=tuple(storage.MATERIAL_OPTIONS),
    ),
    DialogueQuestion(
        key="action_type",
        prompt="做了哪些学习动作？不确定可跳过。",
        choices=tuple(storage.ACTION_OPTIONS),
    ),
    DialogueQuestion(
        key="sleep_hours",
        prompt="前晚睡眠多少小时？不想记录可跳过。",
    ),
    DialogueQuestion(key="notes", prompt="还有需要保留的备注吗？没有可跳过。"),
    DialogueQuestion(
        key="task_mode",
        prompt="今天的任务模式是什么？可选：稳固、挑战；不确定可跳过。",
        choices=tuple(storage.TASK_MODE_OPTIONS),
    ),
    DialogueQuestion(
        key="support_level",
        prompt="今天的支持层级是什么？可选：独立、查文档、与 AI 协作；不确定可跳过。",
        choices=tuple(storage.SUPPORT_LEVEL_OPTIONS),
    ),
)

_REST_QUESTIONS = (
    DialogueQuestion(
        key="rest_reason",
        prompt="今天休息或未学习的原因是什么？不想记录可跳过。",
    ),
    DialogueQuestion(
        key="sleep_hours",
        prompt="前晚睡眠多少小时？不想记录可跳过。",
    ),
    DialogueQuestion(key="notes", prompt="还有需要保留的备注吗？没有可跳过。"),
)

_ASSISTANT_TIME_QUESTION = DialogueQuestion(
    key="assistant_time_relation",
    prompt="study-assistant 已有今日计时。你刚才说的时长与它是同一段、互不重叠，还是无法确认？",
    required=True,
    choices=("same", "separate", "unknown"),
)

_STUDY_FIELD_KEYS = {question.key for question in _STUDY_QUESTIONS}
_REST_FIELD_KEYS = {question.key for question in _REST_QUESTIONS}
_KNOWN_FIELD_KEYS = _STUDY_FIELD_KEYS | _REST_FIELD_KEYS | {
    "type",
    "record_date",
    "assistant_time_relation",
}


class DialogueCheckin:
    """保存前只在内存中保存用户明确回答的对话式记录草稿。"""

    def __init__(
        self,
        answers: Mapping[str, Any] | None = None,
        *,
        assistant_hours: float | int | None = None,
    ):
        self._answers: dict[str, Any] = {}
        self.assistant_hours = self._validate_assistant_hours(assistant_hours)
        supplied_answers = dict(answers or {})
        for key in ("type", "record_date"):
            if key in supplied_answers:
                self.answer(key, supplied_answers.pop(key))
        for key, value in supplied_answers.items():
            self.answer(key, value)

    @staticmethod
    def _validate_assistant_hours(value: float | int | None) -> float | None:
        if value is None:
            return None
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or value <= 0
        ):
            return None
        return float(value)

    @property
    def answers(self) -> dict[str, Any]:
        """返回回答副本，调用者无法绕过 ``answer`` 的校验。"""
        return self._answers.copy()

    @property
    def record_type(self) -> str | None:
        value = self._answers.get("type")
        return value if value in {"study", "rest"} else None

    def answer(self, key: str, value: Any) -> None:
        """写入一项已被用户明确回答的结构化值。"""
        if key not in _KNOWN_FIELD_KEYS:
            raise DialogueCheckinError(f"不支持的对话字段: {key}")
        if key != "type":
            self._require_field_for_record_type(key)
        self._answers[key] = self._validate_answer(key, value)

    def questions(self) -> tuple[DialogueQuestion, ...]:
        """返回当前已知类型下应向用户提问的问题。"""
        record_type = self.record_type
        if record_type is None:
            return (_TYPE_QUESTION,)

        questions: list[DialogueQuestion] = [_RECORD_DATE_QUESTION]
        questions.extend(
            _STUDY_QUESTIONS if record_type == "study" else _REST_QUESTIONS
        )
        if record_type == "study" and self._has_relevant_assistant_time():
            questions.insert(3, _ASSISTANT_TIME_QUESTION)
        return tuple(questions)

    def missing_required(self) -> list[str]:
        """返回尚未明确回答的必填问题，不以默认值补齐。"""
        if self.record_type is None:
            return ["type"]

        missing: list[str] = []
        for question in self.questions():
            if question.required and not self._is_explicit_answer(question.key):
                missing.append(question.key)
        return missing

    def build_draft(self) -> dict[str, Any]:
        """基于明确回答生成草稿；未答可选项不会出现在记录中。"""
        missing = self.missing_required()
        if missing:
            raise IncompleteCheckin(missing)

        if self.record_type == "rest":
            return self._build_rest_draft()
        return self._build_study_draft()

    def review(self) -> dict[str, Any]:
        """返回保存前的草稿、未答问题和时间关系提醒。"""
        missing = self.missing_required()
        if missing:
            return {
                "ready": False,
                "record": None,
                "missing": missing,
                "warnings": [],
            }

        return {
            "ready": True,
            "record": self.build_draft(),
            "missing": [],
            "warnings": self._time_relation_warnings() + self._existing_record_warnings(),
        }

    def save(self, *, confirmed: bool) -> dict[str, Any]:
        """仅在调用方已得到用户明确确认时写入主记录。"""
        if confirmed is not True:
            raise ConfirmationRequired()

        record = self.build_draft()
        storage.add_record(
            record,
            record_date=self._answers["record_date"],
            sync_status=True,
        )
        try:
            storage.write_marker()
        except Exception:
            # 标记只用于触发后续反馈，失败不能回滚已经安全保存的主记录。
            pass
        return record

    def _build_study_draft(self) -> dict[str, Any]:
        record: dict[str, Any] = {
            "type": "study",
            "date": self._answers["record_date"],
        }
        for key in (
            "content",
            "duration_hours",
            "assistant_time_relation",
            "stuck_point",
            "status_green",
            "v7_task_ref",
            "estimate_minutes",
            "must_status",
            "variance_reason",
            "status",
            "next_start",
            "category",
            "blocks",
            "mastery",
            "material_type",
            "action_type",
            "sleep_hours",
            "notes",
            "task_mode",
            "support_level",
        ):
            self._copy_explicit_value(record, key)
        return record

    def _build_rest_draft(self) -> dict[str, Any]:
        record: dict[str, Any] = {
            "type": "rest",
            "date": self._answers["record_date"],
        }
        for key in ("rest_reason", "sleep_hours", "notes"):
            self._copy_explicit_value(record, key)
        return record

    def _require_field_for_record_type(self, key: str) -> None:
        """防止跳过类型问题或把一类记录字段静默丢给另一类记录。"""
        if self.record_type is None:
            raise DialogueCheckinError("请先明确回答 type 是 study 还是 rest")

        if key == "record_date":
            return

        if self.record_type == "study":
            allowed = _STUDY_FIELD_KEYS | {"assistant_time_relation"}
            if key == "assistant_time_relation" and not self._has_relevant_assistant_time():
                raise DialogueCheckinError(
                    "仅记录今天且有 assistant 今日计时时才需要 assistant_time_relation"
                )
        else:
            allowed = _REST_FIELD_KEYS

        if key not in allowed:
            raise DialogueCheckinError(
                f"{key} 不适用于 {self.record_type} 记录"
            )

    def _copy_explicit_value(self, record: dict[str, Any], key: str) -> None:
        if key not in self._answers:
            return
        value = self._answers[key]
        if value is None and key != "duration_hours":
            return
        if isinstance(value, str) and not value.strip():
            return
        record[key] = value

    def _is_explicit_answer(self, key: str) -> bool:
        if key not in self._answers:
            return False
        value = self._answers[key]
        if value is None:
            return any(
                question.key == key and question.accepts_unrecorded
                for question in self.questions()
            )
        if isinstance(value, str):
            return bool(value.strip())
        return value is not None

    def _time_relation_warnings(self) -> list[str]:
        if self.record_type != "study" or not self._has_relevant_assistant_time():
            return []

        relation = self._answers.get("assistant_time_relation")
        assistant = f"{self.assistant_hours:g}h"
        if relation == "separate":
            return [
                f"study-assistant：{assistant}；用户已确认与本次时长互不重叠，仍分别展示。"
            ]
        return [
            f"study-assistant：{assistant}；问卷时长与 assistant 时间可能重叠，未合计。"
        ]

    def _has_relevant_assistant_time(self) -> bool:
        """只把 assistant 的“今日”计时关联到同一天的记录。"""
        return (
            self.assistant_hours is not None
            and self._answers.get("record_date") == datetime.date.today().isoformat()
        )

    def _existing_record_warnings(self) -> list[str]:
        """提醒当天已有记录，不擅自覆盖、合并或去重。"""
        record_date = self._answers["record_date"]
        existing_count = sum(
            1 for record in storage.load_all() if record.get("date") == record_date
        )
        if not existing_count:
            return []
        return [
            f"{record_date} 已有 {existing_count} 条记录；本次确认会新增一条，不会覆盖或自动合并。"
        ]

    @staticmethod
    def _validate_answer(key: str, value: Any) -> Any:
        if key == "type":
            if value not in {"study", "rest"}:
                raise DialogueCheckinError("type 必须是 study 或 rest")
            return value

        if key == "record_date":
            if not isinstance(value, str) or not value:
                raise DialogueCheckinError("record_date 必须是 YYYY-MM-DD 日期")
            try:
                return datetime.date.fromisoformat(value).isoformat()
            except ValueError as exc:
                raise DialogueCheckinError(
                    "record_date 必须是 YYYY-MM-DD 日期"
                ) from exc

        if key == "duration_hours" or key == "sleep_hours":
            if value is None:
                return None
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or value < 0
            ):
                raise DialogueCheckinError(f"{key} 必须是有限的非负数或 None")
            return float(value)

        if key == "blocks":
            if not isinstance(value, list):
                raise DialogueCheckinError("blocks 必须是学习块编号列表")
            if len(value) != len(set(value)):
                raise DialogueCheckinError("blocks 不能包含重复编号")
            for block in value:
                if (
                    isinstance(block, bool)
                    or not isinstance(block, int)
                    or not 1 <= block <= storage.MAX_BLOCK
                ):
                    raise DialogueCheckinError(
                        f"学习块编号必须在 1-{storage.MAX_BLOCK} 之间"
                    )
            return sorted(value)

        if key == "mastery":
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
                raise DialogueCheckinError("mastery 必须是 1-5 的整数或 None")
            return value

        if key == "estimate_minutes":
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise DialogueCheckinError(
                    "estimate_minutes 必须是非负整数或 None"
                )
            return value

        if key == "must_status":
            if value is None:
                return None
            if not isinstance(value, str) or value not in storage.MUST_STATUS_OPTIONS:
                raise DialogueCheckinError(
                    "must_status 必须是: "
                    + "、".join(storage.MUST_STATUS_OPTIONS[:-1])
                    + " 或 None"
                )
            return value

        if key == "status":
            if value is None:
                return None
            if value not in storage.STATUS_OPTIONS:
                raise DialogueCheckinError(
                    "status 必须是: " + "、".join(storage.STATUS_OPTIONS)
                )
            return value

        if key == "assistant_time_relation":
            if value not in {"same", "separate", "unknown"}:
                raise DialogueCheckinError(
                    "assistant_time_relation 必须是 same、separate 或 unknown"
                )
            return value

        if key == "task_mode":
            if value is None:
                return None
            if value not in storage.TASK_MODE_OPTIONS:
                raise DialogueCheckinError(
                    "task_mode 必须是: " + "、".join(storage.TASK_MODE_OPTIONS)
                )
            return value

        if key == "support_level":
            if value is None:
                return None
            if value not in storage.SUPPORT_LEVEL_OPTIONS:
                raise DialogueCheckinError(
                    "support_level 必须是: " + "、".join(storage.SUPPORT_LEVEL_OPTIONS)
                )
            return value

        if key in {"material_type", "action_type"}:
            if value is None:
                return None
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise DialogueCheckinError(f"{key} 必须是文本列表或 None")
            allowed = (
                storage.MATERIAL_OPTIONS
                if key == "material_type"
                else storage.ACTION_OPTIONS
            )
            unknown = [item for item in value if item not in allowed]
            if unknown:
                raise DialogueCheckinError(
                    f"{key} 包含不支持的值: {', '.join(unknown)}"
                )
            return value.copy()

        if value is None:
            return None
        if not isinstance(value, str):
            raise DialogueCheckinError(f"{key} 必须是文本或 None")
        return value.strip()


def get_question_schema(
    answers: Mapping[str, Any] | None = None,
    *,
    assistant_hours: float | int | None = None,
) -> list[dict[str, Any]]:
    """返回给外部聊天 agent 的下一批未回答问题结构。"""
    checkin = DialogueCheckin(answers=answers, assistant_hours=assistant_hours)
    answered_keys = checkin.answers
    return [
        question.as_dict()
        for question in checkin.questions()
        if question.key not in answered_keys
    ]
