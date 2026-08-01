"""Allowlisted evidence collection and confirmed AI-assisted closeout."""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from study_trace import execution, green, session_timer, storage, study_record, task_evidence
from study_trace.task_projection import (
    TASK_ATTEMPT_AUTHORITY,
    TASK_ATTEMPT_SCHEMA,
)
from study_trace.workspace import DEFAULT_WORK_ROOT, PracticeWorkspace, WorkspaceError


DEFAULT_ASSISTANT_ENV = Path("C:/.a/study-assistant/server/.env")
OUTCOMES = {"done", "partial", "deferred", "blocked"}
SUPPORT_LEVELS = {"独立", "查文档", "与 AI 协作"}


class CheckinError(RuntimeError):
    """The closeout draft is invalid or cannot be saved."""


def _read_env(path: Path = DEFAULT_ASSISTANT_ENV) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def provider_config() -> dict:
    shared = _read_env()
    return {
        "api_key": os.environ.get("STUDY_TRACE_AI_API_KEY") or shared.get("OPENAI_API_KEY", ""),
        "base_url": os.environ.get("STUDY_TRACE_AI_BASE_URL") or shared.get("OPENAI_BASE_URL", ""),
        "model": os.environ.get("STUDY_TRACE_AI_MODEL") or shared.get("OPENAI_MODEL", ""),
    }


def _draft_dir() -> Path:
    return storage.get_data_dir() / "checkin-drafts"


def save_draft(draft: dict, path: Path | str | None = None) -> Path:
    """Persist an editable draft without touching the learning log."""
    draft_id = str(draft.get("draft_id") or "").strip()
    if not draft_id:
        raise CheckinError("草稿缺少 draft_id")
    target = Path(path) if path is not None else _draft_dir() / f"{draft_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    storage.atomic_write(target, json.dumps(draft, ensure_ascii=False, indent=2))
    return target


def load_draft(path: Path | str) -> dict:
    target = Path(path)
    try:
        draft = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CheckinError(f"无法读取收尾草稿 {target}: {error}") from error
    if not isinstance(draft, dict) or draft.get("schema_version") not in {1, 2}:
        raise CheckinError("收尾草稿格式无效")
    return draft


def collect_evidence(task: dict, *, work_root: Path = DEFAULT_WORK_ROOT) -> list[dict]:
    try:
        return PracticeWorkspace(work_root).collect_outputs(task)
    except WorkspaceError as error:
        raise CheckinError(str(error)) from error


def _call_model(bundle: dict, config: dict) -> dict:
    if not all(config.values()):
        raise CheckinError("AI 配置不完整")
    if bundle.get("execution_model") == task_evidence.CAPABILITY_MODEL:
        prompt = (
            "You draft a task-capability study closeout from allowlisted local facts. "
            "Return one JSON object only. Allowed keys: outcome_summary, blocker, "
            "next_action, theory_notes, prediction, observation, conclusion, questions. "
            "You cannot set outcome, theory_result, practice_result, evidence_level, "
            "support_level, generative_help_used, task revision, action identity, timer, "
            "or evidence facts. questions must be short Chinese questions for facts not "
            "proven by the supplied bundle.\n\n"
            + json.dumps(bundle, ensure_ascii=False)
        )
    else:
        prompt = (
            "You draft a study closeout from allowlisted evidence. Return one JSON object only. "
            "Never infer understanding, independence, blockers, or successful execution from file timestamps. "
            "Allowed keys: outcome_summary, blocker, next_checkpoint, support_level, theory_notes, questions, green_draft. "
            "green_draft may contain only status, summary, claims, missing_checks, evidence_refs, confidence. "
            "Every claim must cite an exact evidence path from the supplied bundle. "
            "You cannot set outcome, theory_gate_passed, checkpoint_results, or authoritative Green status. "
            "questions must be a list of short Chinese questions for facts not proven by evidence.\n\n"
            + json.dumps(bundle, ensure_ascii=False)
        )
    payload = {
        "model": config["model"],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
    }
    request = urllib.request.Request(
        config["base_url"].rstrip("/") + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = json.loads(response.read().decode("utf-8"))
        content = raw["choices"][0]["message"]["content"]
        if content.startswith("```"):
            content = content.strip("`").removeprefix("json").strip()
        result = json.loads(content)
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, json.JSONDecodeError) as error:
        raise CheckinError(f"AI 收尾请求失败: {error}") from error
    if not isinstance(result, dict):
        raise CheckinError("AI 返回值必须是 JSON 对象")
    return result


def _normalized_allowed_refs(values: list[str]) -> dict[Path, str]:
    refs: dict[Path, str] = {}
    for value in values:
        try:
            refs[Path(value).resolve()] = value
        except (OSError, TypeError, ValueError):
            continue
    return refs


def _valid_ref(value: object, allowed: dict[Path, str]) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return allowed.get(Path(value).resolve())
    except (OSError, ValueError):
        return None


def _green_missing_checks(assessment: dict) -> list[str]:
    checks = [f"缺少结构化字段: {field}" for field in assessment.get("missing_fields", [])]
    checks.extend(str(item) for item in assessment.get("errors", []) if str(item).strip())
    return checks


def _sanitize_green_draft(
    value: object,
    *,
    allowed_refs: list[str],
    assessment: dict,
) -> dict:
    candidate = value if isinstance(value, dict) else {}
    allowed = _normalized_allowed_refs(allowed_refs)

    claims: list[dict[str, str]] = []
    for item in candidate.get("claims", []):
        if not isinstance(item, dict):
            continue
        claim = str(item.get("claim") or "").strip()
        evidence_ref = _valid_ref(item.get("evidence_ref"), allowed)
        if claim and evidence_ref:
            claims.append({"claim": claim, "evidence_ref": evidence_ref})

    evidence_refs: list[str] = []
    for item in candidate.get("evidence_refs", []):
        evidence_ref = _valid_ref(item, allowed)
        if evidence_ref and evidence_ref not in evidence_refs:
            evidence_refs.append(evidence_ref)
    for claim in claims:
        if claim["evidence_ref"] not in evidence_refs:
            evidence_refs.append(claim["evidence_ref"])

    missing_checks = [
        str(item).strip()
        for item in candidate.get("missing_checks", [])
        if str(item).strip()
    ] if isinstance(candidate.get("missing_checks"), list) else []
    for item in _green_missing_checks(assessment):
        if item not in missing_checks:
            missing_checks.append(item)

    confidence = candidate.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        confidence = 0.0
    confidence = max(0.0, min(1.0, float(confidence)))
    requested_status = candidate.get("status")
    status = (
        "candidate"
        if requested_status == "candidate"
        and assessment.get("status") == "pass"
        and claims
        and not missing_checks
        else "needs_review"
    )
    return {
        "status": status,
        "summary": str(candidate.get("summary") or "").strip(),
        "claims": claims,
        "missing_checks": missing_checks,
        "evidence_refs": evidence_refs,
        "confidence": confidence,
    }


def _valid_model_fields(
    result: dict,
    *,
    allowed_refs: list[str],
    assessment: dict,
) -> dict:
    allowed: dict = {}
    for key in ("outcome_summary", "blocker", "next_checkpoint", "theory_notes"):
        value = result.get(key)
        if isinstance(value, str):
            allowed[key] = value.strip()
    if result.get("support_level") in SUPPORT_LEVELS:
        allowed["support_level"] = result["support_level"]
    questions = result.get("questions")
    if isinstance(questions, list):
        allowed["questions"] = [str(item).strip() for item in questions if str(item).strip()]
    allowed["green_draft"] = _sanitize_green_draft(
        result.get("green_draft"),
        allowed_refs=allowed_refs,
        assessment=assessment,
    )
    return allowed


def _valid_capability_model_fields(result: dict) -> dict:
    allowed: dict = {}
    for key in (
        "outcome_summary",
        "blocker",
        "next_action",
        "theory_notes",
        "prediction",
        "observation",
        "conclusion",
    ):
        value = result.get(key)
        if isinstance(value, str):
            allowed[key] = value.strip()
    questions = result.get("questions")
    if isinstance(questions, list):
        allowed["questions"] = [
            str(item).strip() for item in questions if str(item).strip()
        ]
    return allowed


def _capability_session(task: dict, card: dict) -> dict | None:
    timer = session_timer.status()
    session = timer.get("last_session") if timer.get("state") == "idle" else timer
    if not isinstance(session, dict):
        return None
    if (
        session.get("task_id") != task.get("id")
        or session.get("action_id") != card.get("action_id")
        or session.get("execution_model") != task_evidence.CAPABILITY_MODEL
    ):
        return None
    return session


def _failed_task_snapshot(task: dict, card: dict, session: dict, error: Exception) -> dict:
    return {
        "schema": task_evidence.EVIDENCE_SCHEMA,
        "task_id": str(task.get("id") or ""),
        "task_revision": task.get("revision"),
        "catalog_revision": str(card.get("catalog_revision") or ""),
        "action_id": str(card.get("action_id") or ""),
        "focus_step_id": str(
            (card.get("focus_step") or {}).get("id")
            if isinstance(card.get("focus_step"), dict)
            else ""
        ),
        "verifier": None,
        "files": [],
        "git_binding": None,
        "timer_session": dict(session),
        "evidence_refs": [],
        "errors": [str(error)],
        "practice_passed": False,
    }


def _prepare_capability_checkin(
    card: dict,
    *,
    use_ai: bool,
    work_root: Path,
) -> dict:
    task = card.get("task") or card
    session = _capability_session(task, card)
    warnings: list[str] = []
    snapshot = None
    if session is None:
        warnings.append("没有找到与当前动作匹配的计时会话。")
    elif session.get("state") != "stopped":
        warnings.append("计时尚未结束；确认保存前请先结束计时。")
    else:
        try:
            snapshot = task_evidence.collect_task_evidence(
                task, card, work_root, session
            )
        except task_evidence.TaskEvidenceError as error:
            snapshot = _failed_task_snapshot(task, card, session, error)
            warnings.append(f"任务证据尚未通过: {error}")

    bundle = {
        "execution_model": task_evidence.CAPABILITY_MODEL,
        "task": {
            "id": task["id"],
            "revision": task.get("revision"),
            "title": task["title"],
            "goal": task.get("goal"),
        },
        "action": {
            "action_id": card.get("action_id"),
            "focus_step_id": (
                (card.get("focus_step") or {}).get("id")
                if isinstance(card.get("focus_step"), dict)
                else None
            ),
        },
        "theory": [
            {
                "topic_id": topic.get("topic_id"),
                "topic_studied": topic.get("topic_studied"),
                "answered_exercises": topic.get("answered_exercises"),
                "time_spent_minutes": topic.get("time_spent_minutes"),
            }
            for topic in card.get("theory", [])
        ],
        "evidence_snapshot": snapshot,
    }
    focus_step = card.get("focus_step") if isinstance(card.get("focus_step"), dict) else {}
    draft = {
        "schema_version": 2,
        "draft_id": str(uuid.uuid4()),
        "created_at": dt.datetime.now().astimezone().isoformat(),
        "task_id": task["id"],
        "task_revision": task.get("revision"),
        "catalog_revision": str(card.get("catalog_revision") or ""),
        "execution_model": task_evidence.CAPABILITY_MODEL,
        "action_id": str(card.get("action_id") or ""),
        "focus_step_id": str(focus_step.get("id") or ""),
        "task_title": task["title"],
        "outcome_summary": "",
        "blocker": "",
        "next_action": "",
        "support_level": None,
        "theory_gate_passed": False,
        "theory_notes": "",
        "prediction": "",
        "observation": "",
        "conclusion": "",
        "generative_help_used": False,
        "outcome": "partial",
        "theory_result": "not_passed",
        "practice_result": "partial",
        "evidence_level": "unverified",
        "session": session,
        "evidence_snapshot": snapshot,
        "questions": [
            "闭卷说明 create、run、join、reclaim 的时间线。",
            "运行前预测哪些输出顺序可以变化？",
            "三次严格运行实际观察到了什么？",
            "最终实现是否使用了生成式答案或旧实现？",
        ],
        "warnings": warnings,
        "source_bundle": bundle,
    }
    if use_ai:
        try:
            model_result = _valid_capability_model_fields(
                _call_model(bundle, provider_config())
            )
            draft.update(
                {key: value for key, value in model_result.items() if key != "questions"}
            )
            if model_result.get("questions"):
                draft["questions"] = model_result["questions"]
        except CheckinError as error:
            draft["warnings"].append(str(error) + "；已退回本地提问流程。")
    return draft


def prepare_checkin(card: dict, *, use_ai: bool = True, work_root: Path = DEFAULT_WORK_ROOT) -> dict:
    task = card.get("task") or card
    if (
        card.get("execution_model") == task_evidence.CAPABILITY_MODEL
        or task.get("execution_model") == task_evidence.CAPABILITY_MODEL
    ):
        return _prepare_capability_checkin(
            card, use_ai=use_ai, work_root=work_root
        )
    checkpoint = card.get("current_checkpoint") or card.get("checkpoint") or {}
    evidence = collect_evidence(task, work_root=work_root)
    evidence_paths = [
        item["path"]
        for item in evidence
        if item["green"] and (
            not checkpoint.get("evidence")
            or Path(item["path"]).resolve()
            == (PracticeWorkspace(work_root).task_dir(task) / checkpoint["evidence"]).resolve()
        )
    ]
    green_assessment = green.assess_green(
        task,
        str(checkpoint.get("id") or ""),
        evidence_paths,
        work_root,
    )
    timer = session_timer.status()
    session = timer.get("last_session") if timer.get("state") == "idle" else timer
    if not isinstance(session, dict) or (
        session.get("task_id") != task.get("id")
        or session.get("checkpoint_id") != checkpoint.get("id")
    ):
        session = None
    bundle = {
        "execution_model": session_timer.LEGACY_MODEL,
        "task": {"id": task["id"], "title": task["title"], "goal": task.get("goal")},
        "checkpoint": {"id": checkpoint.get("id"), "title": checkpoint.get("title")},
        "action": {
            "action_id": card.get("action_id"),
            "focus_step_id": (
                (card.get("focus_step") or {}).get("id")
                if isinstance(card.get("focus_step"), dict)
                else checkpoint.get("id")
            ),
        },
        "theory": [
            {
                "topic_id": topic.get("topic_id"),
                "title": topic.get("title"),
                "topic_studied": topic.get("topic_studied"),
                "answered_exercises": topic.get("answered_exercises"),
                "time_spent_minutes": topic.get("time_spent_minutes"),
            }
            for topic in card.get("theory", [])
        ],
        "evidence": evidence,
        "green_assessment": green_assessment,
        "session": session,
    }
    draft = {
        "schema_version": 1,
        "draft_id": str(uuid.uuid4()),
        "created_at": dt.datetime.now().astimezone().isoformat(),
        "task_id": task["id"],
        "checkpoint_id": checkpoint.get("id"),
        "execution_model": session_timer.LEGACY_MODEL,
        "action_id": str(card.get("action_id") or ""),
        "focus_step_id": str(
            (card.get("focus_step") or {}).get("id")
            if isinstance(card.get("focus_step"), dict)
            else checkpoint.get("id") or ""
        ),
        "task_title": task["title"],
        "outcome": "partial",
        "outcome_summary": "",
        "evidence": evidence_paths,
        "blocker": "",
        "next_checkpoint": checkpoint.get("id"),
        "support_level": None,
        "theory_gate_passed": False,
        "theory_notes": "",
        "joplin_note_id": None,
        "checkpoint_results": {checkpoint.get("id"): "partial"} if checkpoint.get("id") else {},
        "session": session,
        "questions": [
            "这个检查点今天实际完成了什么？",
            "理论题或闭卷口述是否已纠正并通过？",
            "本次属于独立、查文档还是与 AI 协作？",
            "是否有卡点；下一次从哪个检查点开始？",
        ],
        "warnings": [],
        "green_draft": _sanitize_green_draft(
            {},
            allowed_refs=[item["path"] for item in evidence if item.get("exists")],
            assessment=green_assessment,
        ),
        "source_bundle": bundle,
    }
    if session is None:
        draft["warnings"].append("没有找到与当前检查点匹配的计时会话。")
    elif session.get("state") != "stopped":
        draft["warnings"].append("计时尚未结束；确认保存前请先结束计时。")
    if use_ai:
        try:
            model_result = _valid_model_fields(
                _call_model(bundle, provider_config()),
                allowed_refs=[item["path"] for item in evidence if item.get("exists")],
                assessment=green_assessment,
            )
            draft.update({key: value for key, value in model_result.items() if key != "questions"})
            if model_result.get("questions"):
                draft["questions"] = model_result["questions"]
        except CheckinError as error:
            draft["warnings"].append(str(error) + "；已退回本地提问流程。")
    return draft


def _execution_card(card: dict) -> tuple[dict, dict]:
    if not isinstance(card, dict) or not isinstance(card.get("task"), dict):
        raise CheckinError("确认收尾需要当前执行卡，不能只传任务定义")
    contract = card.get("closure_contract")
    if not isinstance(contract, dict) or not isinstance(
        contract.get("theory_gate_blocked"), bool
    ):
        raise CheckinError("当前执行卡缺少理论合同诊断")
    return card["task"], contract


def validate_confirmed(
    draft: dict,
    card: dict,
    *,
    confirmed: bool,
    work_root: Path = DEFAULT_WORK_ROOT,
) -> dict:
    """Build a canonical record from persisted facts without writing it."""
    task = card.get("task") if isinstance(card, dict) else None
    if isinstance(task, dict) and (
        card.get("execution_model") == task_evidence.CAPABILITY_MODEL
        or task.get("execution_model") == task_evidence.CAPABILITY_MODEL
    ):
        return _validate_capability_confirmed(
            draft, card, confirmed=confirmed, work_root=work_root
        )
    if confirmed is not True:
        raise CheckinError("保存前需要明确确认")
    task, closure_contract = _execution_card(card)
    if draft.get("task_id") != task.get("id"):
        raise CheckinError("草稿任务与当前任务不一致")
    action_id = str(card.get("action_id") or "")
    if action_id and draft.get("action_id") != action_id:
        raise CheckinError("草稿不再对应当前动作，请重新生成收尾草稿")
    outcome = draft.get("outcome")
    if outcome not in OUTCOMES:
        raise CheckinError(f"outcome 必须是 {sorted(OUTCOMES)}")
    checkpoint_id = str(draft.get("checkpoint_id") or "")
    records = storage.load_all()
    session_ref = draft.get("session") if isinstance(draft.get("session"), dict) else {}
    session_id = str(session_ref.get("session_id") or "")
    session = session_timer.get_stopped_session(session_id)
    if session is None:
        raise CheckinError(
            "找不到持久化的 stopped 计时会话；请先结束当前任务检查点对应的计时"
        )
    if (
        session.get("task_id") != task["id"]
        or session.get("checkpoint_id") != checkpoint_id
        or (action_id and session.get("action_id") != action_id)
    ):
        raise CheckinError("保存前必须结束当前任务检查点对应的计时")
    if any(record.get("session_id") == session_id for record in records):
        raise CheckinError(f"计时会话已经使用: {session_id}")

    try:
        transition = execution.checkpoint_transition(
            task, records, checkpoint_id, outcome
        )
    except ValueError as error:
        raise CheckinError(str(error)) from error

    evidence = draft.get("evidence")
    if not isinstance(evidence, list) or any(not isinstance(item, str) for item in evidence):
        raise CheckinError("evidence 必须是路径字符串数组")
    workspace = PracticeWorkspace(work_root)
    try:
        evidence = workspace.validate_declared_evidence(
            task, evidence, checkpoint_id=checkpoint_id
        )
    except WorkspaceError as error:
        raise CheckinError(str(error)) from error

    checkpoint_result = transition["checkpoint_result"]
    checkpoint_results = {checkpoint_id: checkpoint_result}
    next_checkpoint = transition["next_checkpoint_id"]
    if outcome == "done":
        if closure_contract["theory_gate_blocked"]:
            raise CheckinError("理论合同或主题引用存在阻断，不能闭环")
        if draft.get("theory_gate_passed") is not True:
            raise CheckinError("理论检查尚未通过，不能闭环")
        green_assessment = green.verify_task(
            task,
            checkpoint_id,
            evidence,
            work_root,
        )
        if green_assessment["status"] != "pass":
            details = [
                *green_assessment.get("missing_fields", []),
                *green_assessment.get("errors", []),
            ]
            raise CheckinError(
                "结构化 Green 证据未通过，不能闭环: "
                + ("; ".join(str(item) for item in details) or "缺少硬事实")
            )
        outcome = transition["effective_outcome"]

    seconds = session.get("elapsed_seconds") if isinstance(session, dict) else None
    hours = round(float(seconds) / 3600, 3) if isinstance(seconds, (int, float)) else None
    record = study_record.build_study_record({
        "type": "study",
        "authority": "confirmed_closeout_v1",
        "duration_hours": hours,
        "duration_source": "study_trace_timer",
        "blocks": [],
        "content": draft.get("outcome_summary") or task["title"],
        "category": "理论 | 编码",
        "task_id": task["id"],
        "v7_task_ref": task["id"],
        "checkpoint_id": checkpoint_id or None,
        "execution_model": session_timer.LEGACY_MODEL,
        "action_id": action_id or None,
        "focus_step_id": str(draft.get("focus_step_id") or "") or None,
        "checkpoint_results": checkpoint_results,
        "outcome": outcome,
        "outcome_summary": draft.get("outcome_summary") or "",
        "evidence": evidence,
        "blocker": draft.get("blocker") or "",
        "next_checkpoint": next_checkpoint,
        "support_level": draft.get("support_level"),
        "theory_gate_passed": draft.get("theory_gate_passed") is True,
        "theory_notes": draft.get("theory_notes") or "",
        "joplin_note_id": draft.get("joplin_note_id"),
        "session_id": session_id,
        "rest_reason": "",
        "notes": "AI 半自动收尾；用户已确认。",
    })
    return record


def _validate_capability_confirmed(
    draft: dict,
    card: dict,
    *,
    confirmed: bool,
    work_root: Path,
) -> dict:
    if confirmed is not True:
        raise CheckinError("保存前需要明确确认")
    task, closure_contract = _execution_card(card)
    action_id = str(card.get("action_id") or "")
    catalog_revision = str(card.get("catalog_revision") or "")
    if not action_id:
        raise CheckinError("当前执行卡缺少 action_id")
    if (
        draft.get("schema_version") != 2
        or draft.get("task_id") != task.get("id")
        or draft.get("task_revision") != task.get("revision")
        or draft.get("catalog_revision") != catalog_revision
        or draft.get("action_id") != action_id
    ):
        raise CheckinError("草稿不再对应当前任务动作或版本，请重新生成收尾草稿")

    records = storage.load_all()
    session_ref = draft.get("session") if isinstance(draft.get("session"), dict) else {}
    session_id = str(session_ref.get("session_id") or "")
    session = session_timer.get_stopped_session(session_id)
    if session is None:
        raise CheckinError("找不到持久化的 stopped 计时会话")
    if (
        session.get("task_id") != task["id"]
        or session.get("action_id") != action_id
        or session.get("execution_model") != task_evidence.CAPABILITY_MODEL
    ):
        raise CheckinError("保存前必须结束当前 action_id 对应的计时")
    if any(record.get("session_id") == session_id for record in records):
        raise CheckinError(f"计时会话已经使用: {session_id}")

    try:
        snapshot = task_evidence.collect_task_evidence(
            task, card, work_root, session
        )
    except task_evidence.TaskEvidenceError as error:
        snapshot = _failed_task_snapshot(task, card, session, error)

    support_level = draft.get("support_level")
    if support_level not in SUPPORT_LEVELS:
        raise CheckinError(f"support_level 必须是 {sorted(SUPPORT_LEVELS)}")
    generative_help_used = draft.get("generative_help_used")
    if not isinstance(generative_help_used, bool):
        raise CheckinError("generative_help_used 必须是布尔值")
    human_fields = {
        key: str(draft.get(key) or "").strip()
        for key in ("prediction", "observation", "conclusion")
    }
    human_complete = all(human_fields.values())
    verifier = snapshot.get("verifier")
    verifier_failed = (
        isinstance(verifier, dict)
        and verifier.get("exit_code") not in {None, 0}
    )
    practice_passed = bool(snapshot.get("practice_passed")) and human_complete
    practice_result = (
        "passed" if practice_passed else "failed" if verifier_failed else "partial"
    )
    if not practice_passed:
        evidence_level = "unverified"
    elif generative_help_used or support_level == "与 AI 协作":
        evidence_level = "supported"
    else:
        evidence_level = "independent"
    theory_result = (
        "passed"
        if draft.get("theory_gate_passed") is True
        and not closure_contract.get("theory_gate_blocked")
        else "not_passed"
    )
    outcome = (
        "done"
        if theory_result == "passed" and evidence_level == "independent"
        else "partial"
    )
    seconds = session.get("elapsed_seconds")
    hours = round(float(seconds) / 3600, 3) if isinstance(seconds, (int, float)) else None
    focus_step = card.get("focus_step") if isinstance(card.get("focus_step"), dict) else {}
    return study_record.build_study_record(
        {
            "type": "study",
            "record_schema": TASK_ATTEMPT_SCHEMA,
            "authority": TASK_ATTEMPT_AUTHORITY,
            "duration_hours": hours,
            "duration_source": "study_trace_timer",
            "blocks": [],
            "content": draft.get("outcome_summary") or task["title"],
            "category": "理论 | 编码",
            "task_id": task["id"],
            "v7_task_ref": task["id"],
            "task_revision": task.get("revision"),
            "catalog_revision": catalog_revision,
            "execution_model": task_evidence.CAPABILITY_MODEL,
            "action_id": action_id,
            "focus_step_id": str(focus_step.get("id") or ""),
            "attempt_kind": (
                "independent"
                if evidence_level == "independent"
                else "supported"
                if evidence_level == "supported"
                else "attempt"
            ),
            "theory_result": theory_result,
            "practice_result": practice_result,
            "evidence_level": evidence_level,
            "support_level": support_level,
            "generative_help_used": generative_help_used,
            "theory_gate_passed": theory_result == "passed",
            "theory_notes": str(draft.get("theory_notes") or ""),
            **human_fields,
            "outcome": outcome,
            "outcome_summary": str(draft.get("outcome_summary") or ""),
            "evidence": [
                str(item) for item in snapshot.get("evidence_refs", []) if str(item)
            ],
            "evidence_facts": snapshot,
            "blocker": str(draft.get("blocker") or ""),
            "next_action": str(draft.get("next_action") or ""),
            "session_id": session_id,
            "rest_reason": "",
            "notes": "任务能力收尾；用户已确认。",
        }
    )


def save_confirmed(
    draft: dict,
    card: dict,
    *,
    confirmed: bool,
    record_date: str | None = None,
    work_root: Path = DEFAULT_WORK_ROOT,
) -> dict:
    record = validate_confirmed(
        draft, card, confirmed=confirmed, work_root=work_root
    )
    try:
        record = storage.add_record(record, record_date=record_date)
    except ValueError as error:
        if "计时会话已使用" in str(error):
            raise CheckinError(str(error)) from error
        raise
    try:
        storage.write_marker()
    except Exception:
        pass
    return record
