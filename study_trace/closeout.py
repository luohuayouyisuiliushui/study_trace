"""Coordinate one confirmed closeout across the study log and Joplin."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from study_trace import ai_checkin, joplin_api
from study_trace.task_projection import TASK_ATTEMPT_SCHEMA
from study_trace.workspace import DEFAULT_WORK_ROOT


CloseoutError = ai_checkin.CheckinError
OUTCOMES = ai_checkin.OUTCOMES
SUPPORT_LEVELS = ai_checkin.SUPPORT_LEVELS


def _joplin_error(state: str) -> str:
    return "Joplin 服务不可用" if state == "unavailable" else "Joplin 同步失败"


def prepare_closeout(
    card: dict,
    *,
    use_ai: bool = True,
    output: Path | str | None = None,
    work_root: Path = DEFAULT_WORK_ROOT,
) -> dict:
    """Prepare and persist one editable closeout draft."""
    draft = ai_checkin.prepare_checkin(card, use_ai=use_ai, work_root=work_root)
    draft_path = ai_checkin.save_draft(draft, output)
    return {"draft": draft, "draft_path": draft_path}


def load_draft(path: Path | str) -> dict:
    """Load a draft through the closeout workflow boundary."""
    return ai_checkin.load_draft(path)


def _joplin_markdown(record: dict, draft: dict) -> str:
    if record.get("record_schema") == TASK_ATTEMPT_SCHEMA:
        return "\n".join(
            [
                f"## {dt.date.today().isoformat()} 任务能力收尾",
                f"- 动作：`{record.get('action_id') or '未记录'}`",
                f"- 结果：{record['outcome']}",
                f"- 理论：{record.get('theory_result') or '未记录'}",
                f"- 实践：{record.get('practice_result') or '未记录'}",
                f"- 证据等级：{record.get('evidence_level') or 'unverified'}",
                f"- 实际完成：{record.get('outcome_summary') or '未记录'}",
                f"- 预测：{record.get('prediction') or '未记录'}",
                f"- 观察：{record.get('observation') or '未记录'}",
                f"- 结论：{record.get('conclusion') or '未记录'}",
                f"- 阻塞：{record.get('blocker') or '无'}",
                f"- 下一动作：{record.get('next_action') or '按当前任务状态刷新'}",
                f"- 支持层级：{record.get('support_level') or '未记录'}",
            ]
        )
    return "\n".join(
        [
            f"## {dt.date.today().isoformat()} 收尾",
            f"- 检查点：`{draft.get('checkpoint_id') or '未记录'}`",
            f"- 结果：{record['outcome']}",
            f"- 实际完成：{record.get('outcome_summary') or '未记录'}",
            f"- 阻塞：{record.get('blocker') or '无'}",
            f"- 下一检查点：{record.get('next_checkpoint') or '任务已闭环'}",
            f"- 支持层级：{record.get('support_level') or '未记录'}",
        ]
    )


def confirm_closeout(
    draft: dict,
    card: dict,
    *,
    confirmed: bool,
    record_date: str | None = None,
    work_root: Path = DEFAULT_WORK_ROOT,
    sync_joplin: bool = True,
    draft_path: Path | str | None = None,
) -> dict:
    """Persist authoritative facts, then append the same facts to Joplin."""
    if confirmed is not True:
        raise ai_checkin.CheckinError("保存前需要明确确认")
    task, _ = ai_checkin._execution_card(card)
    actual_draft = dict(draft)
    joplin_result: dict = {"state": "not_requested", "note_id": None, "error": None}
    candidate_note_id = str(actual_draft.pop("joplin_note_id", "") or "").strip()

    record = ai_checkin.save_confirmed(
        actual_draft,
        card,
        confirmed=confirmed,
        record_date=record_date,
        work_root=work_root,
    )

    if sync_joplin:
        note_id = candidate_note_id
        try:
            if note_id and joplin_api.get_task_note(note_id, task["id"]) is None:
                note_id = ""
            if not note_id:
                note = joplin_api.get_or_create_task_note(task)
                note_id = str(note["id"])
        except (joplin_api.JoplinError, KeyError):
            note_id = ""
            joplin_result.update({"state": "unavailable", "error": _joplin_error("unavailable")})
        if note_id:
            actual_draft["joplin_note_id"] = note_id
            record["joplin_note_id"] = note_id
            joplin_result.update({"state": "pending", "note_id": note_id})

    note_id = joplin_result.get("note_id")
    if note_id:
        try:
            joplin_api.append_confirmed(
                str(note_id),
                _joplin_markdown(record, actual_draft),
                confirmed=True,
            )
            joplin_result["state"] = "appended"
        except joplin_api.JoplinError:
            joplin_result.update({"state": "failed", "error": _joplin_error("failed")})

    if draft_path is not None:
        actual_draft["saved_record_id"] = record.get("record_id")
        actual_draft["saved_at"] = dt.datetime.now().astimezone().isoformat()
        actual_draft["joplin_sync"] = joplin_result
        ai_checkin.save_draft(actual_draft, draft_path)

    return {
        "record": record,
        "draft": actual_draft,
        "joplin": joplin_result,
    }
