"""Build the deterministic phase-2 execution card.

The v7 catalog owns order, practice and acceptance. study_trace records own
practice progress. study-assistant owns theory state. No free-form or retired
external daily log participates in task selection.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

from study_trace import actions, catalog as catalog_domain, review
from study_trace import execution, storage, syllabus
from study_trace.workspace import PracticeWorkspace, WorkspaceError


PLAN_DIR_ENV = catalog_domain.PLAN_DIR_ENV
DEFAULT_PLAN_DIR = catalog_domain.DEFAULT_PLAN_DIR
CATALOG_NAME = catalog_domain.CATALOG_NAME
ASSISTANT_WEB_URL = os.environ.get("STUDY_ASSISTANT_WEB_URL", "http://127.0.0.1:5270").rstrip("/")
READINESS_VALUES = {"low", "normal", "high"}
TRACK_VALUES = {"required", "enhancement"}
SCHEMA_VERSION = catalog_domain.SCHEMA_V3
EVIDENCE_SCHEMA = catalog_domain.EVIDENCE_SCHEMA_V1
VERIFY_COMMAND = catalog_domain.VERIFY_COMMAND
WEEKLY_TARGET = catalog_domain.V3_WEEKLY_TARGET
REVIEW_POLICY = catalog_domain.V3_REVIEW_POLICY
EVIDENCE_CONTRACT = catalog_domain.V3_EVIDENCE_CONTRACT
COMPLETION_CONTRACT_FIELDS = catalog_domain.COMPLETION_CONTRACT_FIELDS
_MARKDOWN = re.compile(r"[`*_~]+")
_SPACE = re.compile(r"\s+")


class DailyPlanError(RuntimeError):
    """The execution card sources are invalid or unavailable."""


def resolve_catalog_path(path: Path | str | None = None) -> Path:
    return catalog_domain.resolve_catalog_path(path)


def _normalized(value: object) -> str:
    return _SPACE.sub("", _MARKDOWN.sub("", str(value or "")).lower())


def load_catalog(path: Path | str | None = None) -> dict:
    try:
        return catalog_domain.load_catalog(path)
    except catalog_domain.CatalogError as error:
        raise DailyPlanError(str(error)) from error


def _assistant_topics(plan: dict | None) -> dict[str, dict]:
    if not isinstance(plan, dict):
        return {}
    return {
        topic["id"]: topic
        for topic in plan.get("topics", [])
        if isinstance(topic, dict) and isinstance(topic.get("id"), str)
    }


def _resolved_theory(
    task: dict,
    assistant_plan: dict | None,
    assistant_plan_id: str,
) -> tuple[list[dict], list[str]]:
    by_id = _assistant_topics(assistant_plan)
    result: list[dict] = []
    warnings: list[str] = []
    for expected in task.get("theory", []):
        topic = by_id.get(expected.get("topic_id"))
        topic_id = str(topic.get("id") if topic else expected.get("topic_id"))
        item = {
            "topic_id": topic_id,
            "title": str(topic.get("title") if topic else expected.get("title")),
            "sections": list(expected.get("sections", [])),
            "available": topic is not None,
            "url": f"{ASSISTANT_WEB_URL}/#/plan/{assistant_plan_id}/topic/{topic_id}?practice=1",
        }
        if topic is None:
            item.update(
                {
                    "detail_available": False,
                    "topic_studied": False,
                    "time_spent_minutes": 0.0,
                    "answered_exercises": 0,
                    "weak_points": [],
                }
            )
            warnings.append(f"缺少 study-assistant 主题: {item['title']} ({topic_id})")
        else:
            item.update(
                {
                    "detail_available": topic.get("detailAvailable") is True,
                    "topic_studied": topic.get("studied") is True,
                    "time_spent_minutes": round(float(topic.get("timeSpentSeconds") or 0) / 60, 1),
                    "answered_exercises": int(topic.get("answeredExercises") or 0),
                    "weak_points": list(topic.get("weakPoints") or []),
                }
            )
        result.append(item)
    return result, warnings


def build_daily_plan(
    *,
    date: dt.date | str | None = None,
    readiness: str | None = None,
    stop_at: str | None = None,
    task_override: str | None = None,
    track: str = "required",
    catalog_path: Path | str | None = None,
    records: list[dict] | None = None,
    assistant_plan: dict | None = None,
    work_root: Path | str | None = None,
    now: dt.datetime | None = None,
) -> dict:
    target_date = (
        date if isinstance(date, dt.date)
        else dt.date.fromisoformat(date) if isinstance(date, str)
        else dt.date.today()
    )
    if readiness is not None and readiness not in READINESS_VALUES:
        raise DailyPlanError("readiness 必须是 low、normal 或 high")
    if track not in TRACK_VALUES:
        raise DailyPlanError("track 必须是 required 或 enhancement")
    if stop_at and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", stop_at):
        raise DailyPlanError("stop_at 必须是 HH:MM")

    catalog = load_catalog(catalog_path)
    actual_records = storage.load_all() if records is None else records
    try:
        state = execution.catalog_state(
            catalog["tasks"], actual_records, task_override=task_override, track=track
        )
    except ValueError as error:
        raise DailyPlanError(str(error)) from error
    cursor = state["cursor"]
    progress = state["progress"]
    schema_version = int(catalog["schema_version"])
    action_guidance = (
        {
            "low": "只做当前检查点；未闭环就保存 partial，明天从同一检查点继续。",
            "normal": "闭环当前检查点；完成后刷新执行卡，再决定是否继续。",
            "high": "仍先闭环当前检查点；有余力时刷新执行卡领取下一个，不预先堆任务。",
        }
        if schema_version == catalog_domain.SCHEMA_V3
        else {
            "low": "只做当前动作；未闭环就保存 partial，明天从同一动作继续。",
            "normal": "闭环当前动作；完成后刷新执行卡，再决定是否继续。",
            "high": "仍先闭环当前动作；有余力时刷新执行卡领取下一个，不预先堆任务。",
        }
    )
    task_states = [
        execution.project_task_state(task, actual_records)
        for task in catalog["tasks"]
    ]
    review_queue = review.project_review_queue(
        actual_records,
        catalog["review_policy"],
        target_date,
        current_task_revisions={
            str(task["id"]): task["revision"]
            for task in catalog["tasks"]
            if isinstance(task, dict) and task.get("id")
        },
    )
    action = actions.select_action(
        catalog,
        task_states,
        review_queue=review_queue,
        readiness=readiness or "normal",
        stop_at=stop_at,
        today=target_date,
        track=track,
        now=now,
    )
    base = {
        "state": "ready",
        "date": target_date.isoformat(),
        "phase": catalog["phase"],
        "catalog_revision": catalog["catalog_revision"],
        "schema_version": schema_version,
        "review_policy": dict(catalog["review_policy"]),
        "review_queue": review_queue,
        "track": track,
        "catalog": str(resolve_catalog_path(catalog_path)),
        "inputs": {"readiness": readiness, "stop_at": stop_at},
        "stop_boundary_reached": bool(
            isinstance(action, dict) and action.get("stop_boundary_reached")
        ),
        "flex_guidance": action_guidance[readiness or "normal"],
        "warnings": [],
        "progress": progress,
        "source_priority": [
            "学习计划 v7 phase2_tasks.json：顺序、实践、产物、验收",
            "study_trace：当前动作和已确认的实践闭环事实",
            "study-assistant：独立的理论、练习、计时和薄弱点状态",
        ],
        "cards": [],
    }
    if schema_version == catalog_domain.SCHEMA_V3:
        base["weekly_target"] = dict(catalog["weekly_target"])
        base["evidence_contract"] = dict(catalog["evidence_contract"])
    else:
        base["scheduling_policy"] = dict(catalog["scheduling_policy"])
        base["evidence_contracts"] = dict(catalog["evidence_contracts"])
        base["phase_exit_policy"] = dict(catalog["phase_exit_policy"])
    if cursor["complete"] and action is None:
        base["state"] = (
            "phase_complete_pending_review" if track == "required" else "track_complete"
        )
        base["message"] = (
            "必修任务已完成；运行阶段二回归和口述验收，人工确认后才能进入阶段三。"
            if track == "required" else "增强任务已完成。"
        )
        return base

    if action is None:
        raise DailyPlanError("当前任务存在但无法派生唯一执行动作")
    task = action.get("task") or next(
        (candidate for candidate in catalog["tasks"]
         if isinstance(candidate, dict)
         and candidate.get("id") == action.get("task_id")),
        None,
    )
    if not isinstance(task, dict):
        raise DailyPlanError("当前动作缺少任务定义")
    checkpoint = cursor.get("checkpoint")
    assistant_diagnostic = None
    if assistant_plan is None:
        assistant_plan, assistant_diagnostic = syllabus.load_plan_with_diagnostic(
            catalog["assistant_plan_id"]
        )
    else:
        try:
            assistant_plan = syllabus._plan_from_payload(assistant_plan)
        except syllabus.AssistantWriteError as error:
            assistant_plan = None
            assistant_diagnostic = str(error)
    if assistant_plan is None:
        if assistant_diagnostic:
            base["warnings"].append(
                f"{assistant_diagnostic}；实践卡仍可使用。"
            )
        else:
            base["warnings"].append("study-assistant 计划不可用；实践卡仍可使用。")
    missing_reference_ids = syllabus.verify_theory_references(catalog, assistant_plan)
    base["warnings"].extend(
        f"缺少 study-assistant 主题 ID: {topic_id}"
        for topic_id in missing_reference_ids
    )
    theory, theory_warnings = _resolved_theory(
        task, assistant_plan, catalog["assistant_plan_id"]
    )
    base["warnings"].extend(theory_warnings)
    contract = catalog["completion_contract"]
    practice_workspace = PracticeWorkspace(work_root)
    try:
        host_workdir = str(practice_workspace.task_dir(task))
    except WorkspaceError as error:
        raise DailyPlanError(str(error)) from error
    common_card = {
        **task,
        "task": task,
        **action,
        "catalog_revision": catalog["catalog_revision"],
        "theory": theory,
        "theory_state_is_independent": True,
        "host_workdir": host_workdir,
        "workspace_root": str(practice_workspace.root),
        "joplin_title": f"[{task['id']}] {task['title']}",
        "closure_contract": {
            "requires_theory_gate": contract["theory_gate"] and bool(task.get("theory_gate")),
            "theory_gate_blocked": bool(assistant_diagnostic or missing_reference_ids),
            "requires_practice": contract["practice"],
            "requires_nonempty_evidence_file": contract["nonempty_evidence_file"],
            "requires_confirmed_checkin": contract["confirmed_record"],
            "phase_advance_is_manual": contract["manual_phase_advance"],
        },
    }
    if action.get("kind") in {"review", "reinforcement"}:
        card = common_card
    elif action["execution_model"] == catalog_domain.LEGACY_MODEL:
        if not isinstance(checkpoint, dict):
            raise DailyPlanError("当前旧模型动作缺少 checkpoint")
        checkpoints = execution.task_checkpoints(task)
        checkpoint_index = next(
            index
            for index, item in enumerate(checkpoints)
            if item["id"] == checkpoint["id"]
        )
        card = {
            **common_card,
            "current_checkpoint": checkpoint,
            "next_checkpoint": (
                checkpoints[checkpoint_index + 1]
                if checkpoint_index + 1 < len(checkpoints)
                else None
            ),
            "completed_checkpoints": cursor["completed_checkpoints"],
            "checkpoint_position": checkpoint_index + 1,
            "checkpoint_count": len(checkpoints),
        }
    else:
        card = common_card
    base["cards"].append(card)
    return base


def format_markdown(plan: dict) -> str:
    lines = [f"# {plan['date']} 阶段二执行卡"]
    if plan["state"] != "ready":
        return "\n".join([*lines, "", plan.get("message", "当前没有任务。")]) + "\n"
    card = plan["cards"][0]
    if card.get("execution_model") == catalog_domain.CAPABILITY_MODEL:
        focus = card.get("focus_step") or {}
        lines.extend(
            [
                "",
                f"## [{card['id']}] {card['title']}",
                f"- 当前动作：`{card['action_id']}` {card['current_action']}",
                f"- 指导来源：`{focus.get('id', '-')}` {focus.get('title', '')}",
                f"- 理论状态：{card['theory_state']}",
                f"- 实践证据：{card['practice_state']}",
                f"- 目标：{card['goal']}",
                f"- Windows 共享目录：`{card['host_workdir']}`",
                f"- 当日弹性：{plan['flex_guidance']}",
                "",
                f"现在只做：`{card['current_action']}`",
            ]
        )
        return "\n".join(lines) + "\n"
    checkpoint = card["current_checkpoint"]
    lines.extend(
        [
            "",
            f"## [{card['id']}] {card['title']}",
            f"- 轨道：{card['track']}；模式：{card['mode']}",
            f"- 当前检查点：`{checkpoint['id']}` {checkpoint['title']}",
            f"- 独立实践：{checkpoint.get('practice') or checkpoint['title']}",
            (
                f"- 当前证据：`{checkpoint['evidence']}`"
                if checkpoint.get("evidence")
                else "- 当前证据：按任务产物列表保存"
            ),
            f"- 检查点进度：{card['checkpoint_position']}/{card['checkpoint_count']}",
            f"- 目标：{card['goal']}",
            f"- Ubuntu 目录：`{card['workdir']}`",
            f"- Windows 共享目录：`{card['host_workdir']}`",
            f"- Joplin：`{card['joplin_title']}`",
            f"- 当日弹性：{plan['flex_guidance']}",
        ]
    )
    if plan["inputs"].get("stop_at"):
        lines.append(f"- 最晚收尾时间：`{plan['inputs']['stop_at']}`（到点先结束计时并保存当前事实）")
    if card["theory"]:
        lines.extend(["", "### 定向理论"])
        for topic in card["theory"]:
            sections = "；".join(topic["sections"]) or "按任务目标查阅"
            lines.append(
                f"- [{topic['title']}]({topic['url']})：{sections}；"
                f"题目已答 {topic['answered_exercises']}，理论学习状态独立于实践。"
            )
    lines.extend(["", "### 产物与 Green"])
    lines.extend(f"- `{output}`" for output in card.get("outputs", []))
    lines.extend(["", "### 任务闭环"])
    lines.extend(f"- {item}" for item in card.get("done", []))
    if plan["warnings"]:
        lines.extend(["", "### 核对提示"])
        lines.extend(f"- {warning}" for warning in dict.fromkeys(plan["warnings"]))
    lines.extend(
        [
            "",
            "理论检查、实践、非空证据文件和确认记录缺一不可；主题 done 不自动完成实践。",
            "",
            f"现在只做：`{checkpoint['title']}`",
        ]
    )
    return "\n".join(lines) + "\n"


def format_json(plan: dict) -> str:
    return json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
