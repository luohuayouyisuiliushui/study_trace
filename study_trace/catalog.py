"""Load and validate generated phase-two runtime catalogs."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from study_trace import execution


PLAN_DIR_ENV = "STUDY_PLAN_V7_DIR"
DEFAULT_PLAN_DIR = Path("C:/.a/学习计划v7")
CATALOG_NAME = "phase2_tasks.json"
SCHEMA_V3 = 3
SCHEMA_V4 = 4
LEGACY_MODEL = "checkpoint-closure-v1"
CAPABILITY_MODEL = "task-capability-v1"
EXECUTION_MODELS = {LEGACY_MODEL, CAPABILITY_MODEL}
TRACK_VALUES = {"required", "enhancement"}
TASK_ROLES = {"foundation", "supporting", "capstone", "enhancement"}
EVIDENCE_SCHEMA_V1 = "green-evidence-v1"
EVIDENCE_SCHEMA_V2 = "task-evidence-v2"
CAPABILITY_THEORY_MODE = "closed-book-oral"
CAPABILITY_RESOURCE_TYPES = frozenset({
    "compiler",
    "man-pages",
    "generative-ai",
    "existing-solution",
})
VERIFY_COMMAND = "./verify.sh"
V3_WEEKLY_TARGET = {
    "minimum_done": 10,
    "maximum_done": 12,
    "count_only_confirmed_done": True,
    "reviews_count_toward_target": False,
}
V3_REVIEW_POLICY = {
    "interval_days": [1, 7, 30],
    "failure_action": "reinforcement",
}
V3_EVIDENCE_CONTRACT = {
    "schema": EVIDENCE_SCHEMA_V1,
    "required_fields": [
        "command",
        "exit_code",
        "prediction",
        "observation",
        "actual_result",
        "conclusion",
    ],
    "task_completion_requires": ["git_commit", "verify_command"],
}
V4_SCHEDULING_POLICY = {
    "single_action": True,
    "stop_at_blocks_new_actions": True,
}
V4_REVIEW_POLICY = {
    "dimensions": ["theory", "practice"],
    "pass_intervals_days": [1, 3, 7, 14, 30],
    "failure_action": "reinforcement",
    "daily_priority_limit": 1,
}
V4_EVIDENCE_CONTRACTS = {
    LEGACY_MODEL: V3_EVIDENCE_CONTRACT,
    CAPABILITY_MODEL: {
        "schema": EVIDENCE_SCHEMA_V2,
        "automatic_fields": [
            "verifier",
            "files",
            "git_binding",
            "timer_session",
            "catalog_revision",
            "task_revision",
        ],
        "human_fields": [
            "prediction",
            "observation",
            "conclusion",
            "support_level",
            "generative_help_used",
        ],
        "task_completion_requires": [
            "theory_passed",
            "independent_practice",
            "artifact_binding",
            "stopped_timer",
            "user_confirmation",
        ],
    },
}
V4_PHASE_EXIT_POLICY = {"active_model": "required-tasks-v1"}
COMPLETION_CONTRACT_FIELDS = {
    "theory_gate",
    "practice",
    "nonempty_evidence_file",
    "confirmed_record",
    "manual_phase_advance",
}
COMMON_TASK_FIELDS = {
    "id",
    "milestone",
    "title",
    "mode",
    "source_section",
    "workdir",
    "source_ref",
    "theory",
    "goal",
    "outputs",
    "observation",
    "done",
    "aliases",
    "checkpoints",
    "theory_gate",
    "note_policy",
    "revision",
    "supersedes",
    "verify_command",
}
TASK_ID_RE = re.compile(r"phase2-[a-z0-9-]+")
CHECKPOINT_ID_RE = re.compile(r"phase2-[a-z0-9-]+-cp\d{2}")


class CatalogError(RuntimeError):
    """The generated runtime catalog is invalid or unavailable."""


def resolve_catalog_path(path: Path | str | None = None) -> Path:
    if path is not None:
        candidate = Path(path)
        return candidate / CATALOG_NAME if candidate.is_dir() else candidate
    return Path(os.environ.get(PLAN_DIR_ENV, DEFAULT_PLAN_DIR)) / CATALOG_NAME


def execution_model(task: dict, *, schema_version: int) -> str:
    if schema_version == SCHEMA_V3:
        return LEGACY_MODEL
    value = task.get("execution_model")
    if value not in EXECUTION_MODELS:
        raise CatalogError(
            "runtime schema v4 task requires a known execution_model"
        )
    return str(value)


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _positive_int(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, int) and value >= 1


def _safe_relative_path(value: object) -> str | None:
    if not _text(value):
        return None
    raw = str(value).replace("\\", "/")
    path = PurePosixPath(raw)
    windows = PureWindowsPath(str(value))
    if path.is_absolute() or windows.is_absolute() or windows.drive or ".." in path.parts:
        return None
    return str(path)


def _evidence_path(value: object) -> str | None:
    normalized = _safe_relative_path(value)
    if normalized is None:
        return None
    path = PurePosixPath(normalized)
    parents = {part.lower() for part in path.parts[:-1]}
    return normalized if "evidence" in parents or "evidence" in path.name.lower() else None


def _validate_supersedes(
    value: object,
    *,
    pattern: re.Pattern[str],
    own_id: str,
    label: str,
) -> None:
    if (
        not isinstance(value, list)
        or len(value) != len(set(value))
        or own_id in value
        or any(not isinstance(item, str) or pattern.fullmatch(item) is None for item in value)
    ):
        raise CatalogError(f"{label} supersedes 无效")


def _normalize_task(task: dict) -> dict:
    normalized = dict(task)
    normalized.setdefault("track", "required")
    checkpoints = execution.task_checkpoints(normalized)
    normalized["checkpoints"] = [
        {
            **item,
            "id": str(item["id"]),
            "title": str(item.get("title") or item.get("action") or ""),
        }
        for item in checkpoints
    ]
    theory_sections = [
        section
        for reference in normalized.get("theory", [])
        for section in reference.get("sections", [])
    ]
    normalized.setdefault(
        "theory_gate",
        {
            "required_sections": theory_sections,
            "verification": "exercise_or_oral",
            "oral_prompts": [
                f"不用看笔记解释：{normalized.get('goal', normalized.get('title', '当前任务'))}",
                f"说明什么现象不能单独证明结论：{normalized.get('observation', '')}",
            ],
        },
    )
    outputs = [str(item) for item in normalized.get("outputs", [])]
    normalized.setdefault(
        "note_policy",
        {
            "personal": "joplin",
            "code_documents": [item for item in outputs if item.lower().endswith(".md")],
            "evidence_files": [item for item in outputs if _evidence_path(item)],
        },
    )
    return normalized


def _validate_completion_contract(catalog: dict) -> None:
    contract = catalog.get("completion_contract")
    if not isinstance(contract, dict):
        raise CatalogError("阶段二任务图必须包含 completion_contract")
    missing = COMPLETION_CONTRACT_FIELDS - set(contract)
    if missing:
        raise CatalogError(
            "completion_contract 缺少字段: " + ", ".join(sorted(missing))
        )
    if any(not isinstance(contract[field], bool) for field in COMPLETION_CONTRACT_FIELDS):
        raise CatalogError("completion_contract 字段必须是布尔值")


def _validate_common_task(task: dict, *, schema_version: int) -> None:
    missing = COMMON_TASK_FIELDS - set(task)
    if missing:
        raise CatalogError(
            f"任务 {task.get('id', '')} 缺少字段: {', '.join(sorted(missing))}"
        )
    task_id = task.get("id")
    if not isinstance(task_id, str) or TASK_ID_RE.fullmatch(task_id) is None:
        raise CatalogError(f"任务 id 无效: {task_id!r}")
    if task.get("track", "required") not in TRACK_VALUES:
        raise CatalogError(f"任务 {task_id} track 无效: {task.get('track')}")
    if not _positive_int(task.get("revision")):
        raise CatalogError(f"schema v{schema_version} 任务 {task_id} revision 必须是正整数")
    _validate_supersedes(
        task.get("supersedes"), pattern=TASK_ID_RE, own_id=task_id, label=f"任务 {task_id}"
    )
    if task.get("verify_command") != VERIFY_COMMAND:
        raise CatalogError(
            f"schema v{schema_version} 任务 {task_id} verify_command 必须是 {VERIFY_COMMAND}"
        )
    outputs = task.get("outputs")
    if not isinstance(outputs, list) or not outputs:
        raise CatalogError(f"任务 {task_id} outputs 必须是非空数组")
    if any(_safe_relative_path(item) is None for item in outputs):
        raise CatalogError(f"任务 {task_id} outputs 包含不安全路径")
    theory_gate = task.get("theory_gate")
    if not isinstance(theory_gate, dict):
        raise CatalogError(f"任务 {task_id} theory_gate 必须是对象")
    note_policy = task.get("note_policy")
    if not isinstance(note_policy, dict) or note_policy.get("personal") != "joplin":
        raise CatalogError(f"任务 {task_id} note_policy 无效")


def _validate_checkpoint_identity(checkpoint: dict, task_id: str, schema_version: int) -> str:
    checkpoint_id = checkpoint.get("id")
    if (
        not isinstance(checkpoint_id, str)
        or CHECKPOINT_ID_RE.fullmatch(checkpoint_id) is None
        or not checkpoint_id.startswith(task_id + "-cp")
    ):
        raise CatalogError(f"任务 {task_id} 检查点 id 无效: {checkpoint_id!r}")
    if not _positive_int(checkpoint.get("revision")):
        raise CatalogError(
            f"schema v{schema_version} 检查点 {checkpoint_id} revision 必须是正整数"
        )
    _validate_supersedes(
        checkpoint.get("supersedes"),
        pattern=CHECKPOINT_ID_RE,
        own_id=checkpoint_id,
        label=f"检查点 {checkpoint_id}",
    )
    if not _text(checkpoint.get("title")):
        raise CatalogError(f"检查点 {checkpoint_id} title 必须是非空文本")
    return checkpoint_id


def _validate_legacy_task(task: dict, *, schema_version: int) -> None:
    task_id = str(task["id"])
    checkpoints = task.get("checkpoints")
    if not isinstance(checkpoints, list) or not checkpoints:
        raise CatalogError(f"任务 {task_id} checkpoints 必须是非空数组")
    for checkpoint in checkpoints:
        if not isinstance(checkpoint, dict):
            raise CatalogError(f"任务 {task_id} checkpoint 必须是对象")
        checkpoint_id = _validate_checkpoint_identity(checkpoint, task_id, schema_version)
        for field in ("practice", "evidence"):
            if not _text(checkpoint.get(field)):
                raise CatalogError(
                    f"schema v{schema_version} 检查点 {checkpoint_id} 缺少非空 {field}"
                )
        if _evidence_path(checkpoint.get("evidence")) is None:
            raise CatalogError(f"schema v{schema_version} 检查点 {checkpoint_id} evidence 无效")
        if checkpoint.get("evidence_schema") != EVIDENCE_SCHEMA_V1:
            raise CatalogError(
                f"schema v{schema_version} 检查点 {checkpoint_id} evidence_schema 必须是 {EVIDENCE_SCHEMA_V1}"
            )


def _validate_capability_task(task: dict) -> None:
    task_id = str(task["id"])
    for field in ("task_role", "capability_ids", "entry_policy", "capability_gate"):
        if field not in task:
            raise CatalogError(f"task-capability-v1 任务 {task_id} 缺少 {field}")
    if task.get("task_role") not in TASK_ROLES:
        raise CatalogError(f"task-capability-v1 任务 {task_id} task_role 无效")
    capability_ids = task.get("capability_ids")
    if (
        not isinstance(capability_ids, list)
        or not capability_ids
        or any(not _text(item) for item in capability_ids)
    ):
        raise CatalogError(f"task-capability-v1 任务 {task_id} capability_ids 无效")
    if task.get("entry_policy") != "quick-revalidation-v1":
        raise CatalogError(f"task-capability-v1 任务 {task_id} entry_policy 无效")
    gate = task.get("capability_gate")
    required_gate_fields = {
        "theory_mode",
        "practice_challenge",
        "allowed_resources",
        "forbidden_resources",
        "focus_step_id",
        "evidence_file",
        "required_outputs",
        "required_runs",
    }
    if not isinstance(gate, dict):
        raise CatalogError(f"task-capability-v1 任务 {task_id} capability_gate 无效")
    missing_gate_fields = sorted(required_gate_fields - set(gate))
    if missing_gate_fields:
        raise CatalogError(
            f"task-capability-v1 任务 {task_id} capability_gate 缺少: "
            f"{', '.join(missing_gate_fields)}"
        )
    if gate.get("theory_mode") != CAPABILITY_THEORY_MODE:
        raise CatalogError(
            f"task-capability-v1 任务 {task_id} theory_mode 必须是 {CAPABILITY_THEORY_MODE}"
        )
    if not _text(gate.get("practice_challenge")):
        raise CatalogError(f"task-capability-v1 任务 {task_id} practice_challenge 无效")
    for field in ("allowed_resources", "forbidden_resources"):
        values = gate.get(field)
        if (
            not isinstance(values, list)
            or any(not isinstance(item, str) or not item.strip() for item in values)
            or len(values) != len(set(values))
            or any(item not in CAPABILITY_RESOURCE_TYPES for item in values)
        ):
            raise CatalogError(f"task-capability-v1 任务 {task_id} {field} 无效")
    overlap = set(gate["allowed_resources"]) & set(gate["forbidden_resources"])
    if overlap:
        raise CatalogError(
            f"task-capability-v1 任务 {task_id} 资源枚举冲突: {', '.join(sorted(overlap))}"
        )
    focus_step_id = gate.get("focus_step_id")
    if not _text(focus_step_id) or not focus_step_id.startswith(task_id + "-cp"):
        raise CatalogError(f"task-capability-v1 任务 {task_id} focus_step_id 无效")
    if not any(
        isinstance(checkpoint, dict)
        and str(checkpoint.get("id") or "") == focus_step_id
        for checkpoint in task.get("checkpoints", [])
    ):
        raise CatalogError(
            f"task-capability-v1 任务 {task_id} focus_step_id 必须归属当前任务"
        )
    evidence_file = _evidence_path(gate.get("evidence_file"))
    if evidence_file is None or evidence_file not in task["outputs"]:
        raise CatalogError(f"task-capability-v1 任务 {task_id} evidence_file 无效")
    required_outputs = gate.get("required_outputs")
    if (
        not isinstance(required_outputs, list)
        or not required_outputs
        or any(item not in task["outputs"] for item in required_outputs)
    ):
        raise CatalogError(f"task-capability-v1 任务 {task_id} required_outputs 无效")
    if not _positive_int(gate.get("required_runs")):
        raise CatalogError(f"task-capability-v1 任务 {task_id} required_runs 无效")
    checkpoints = task.get("checkpoints")
    if not isinstance(checkpoints, list) or not checkpoints:
        raise CatalogError(f"task-capability-v1 任务 {task_id} checkpoints 必须是非空数组")
    for checkpoint in checkpoints:
        if not isinstance(checkpoint, dict):
            raise CatalogError(f"task-capability-v1 任务 {task_id} checkpoint 必须是对象")
        checkpoint_id = _validate_checkpoint_identity(checkpoint, task_id, SCHEMA_V4)
        forbidden = {"practice", "evidence", "evidence_schema"} & set(checkpoint)
        if forbidden:
            raise CatalogError(
                f"task-capability-v1 检查点 {checkpoint_id} 禁止字段: {', '.join(sorted(forbidden))}"
            )
        for field in ("action", "evidence_hint"):
            if not _text(checkpoint.get(field)):
                raise CatalogError(
                    f"task-capability-v1 检查点 {checkpoint_id} 缺少非空 {field}"
                )


def _validate_projection(catalog_path: Path, catalog: dict) -> None:
    metadata = catalog.get("projection_metadata")
    if not isinstance(metadata, dict):
        raise CatalogError("runtime schema v4 缺少 projection_metadata")
    if metadata.get("compiler_version") != "phase2-catalog-compiler-v2":
        raise CatalogError("runtime schema v4 compiler_version 无效")
    canonical_name = metadata.get("canonical_file")
    if not isinstance(canonical_name, str) or Path(canonical_name).name != canonical_name:
        raise CatalogError("runtime schema v4 canonical_file 无效")
    canonical_path = catalog_path.with_name(canonical_name)
    try:
        actual = hashlib.sha256(canonical_path.read_bytes()).hexdigest()
    except OSError as error:
        raise CatalogError(f"无法读取 runtime canonical 文件: {canonical_path}") from error
    expected = str(metadata.get("canonical_sha256") or "")
    if not hmac.compare_digest(actual, expected):
        raise CatalogError("runtime canonical SHA-256 与生成投影不一致")


def _validate_catalog(catalog_path: Path, catalog: object) -> dict:
    if not isinstance(catalog, dict):
        raise CatalogError("阶段二任务图根节点必须是对象")
    schema_version = catalog.get("schema_version")
    if schema_version not in {SCHEMA_V3, SCHEMA_V4}:
        raise CatalogError("阶段二任务图必须使用 schema_version 3 或 4")
    if not _text(catalog.get("catalog_revision")):
        raise CatalogError("阶段二任务图缺少非空 catalog_revision")
    if schema_version == SCHEMA_V3:
        for field, expected in (
            ("weekly_target", V3_WEEKLY_TARGET),
            ("review_policy", V3_REVIEW_POLICY),
            ("evidence_contract", V3_EVIDENCE_CONTRACT),
        ):
            if catalog.get(field) != expected:
                raise CatalogError(f"阶段二任务图 {field} 与 schema v3 合同不一致")
    else:
        _validate_projection(catalog_path, catalog)
        for field, expected in (
            ("scheduling_policy", V4_SCHEDULING_POLICY),
            ("review_policy", V4_REVIEW_POLICY),
            ("evidence_contracts", V4_EVIDENCE_CONTRACTS),
            ("phase_exit_policy", V4_PHASE_EXIT_POLICY),
        ):
            if catalog.get(field) != expected:
                raise CatalogError(f"阶段二任务图 {field} 与 schema v4 合同不一致")
        if "weekly_target" in catalog:
            raise CatalogError("schema v4 不允许 weekly_target")
    _validate_completion_contract(catalog)
    tasks = catalog.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise CatalogError("阶段二任务图必须包含非空 tasks 数组")
    seen_tasks: set[str] = set()
    seen_checkpoints: set[str] = set()
    normalized_tasks: list[dict] = []
    for original in tasks:
        if not isinstance(original, dict):
            raise CatalogError("tasks 条目必须是对象")
        _validate_common_task(original, schema_version=schema_version)
        task = _normalize_task(original)
        task_id = str(task["id"])
        if task_id in seen_tasks:
            raise CatalogError(f"任务 id 重复: {task_id}")
        seen_tasks.add(task_id)
        model = execution_model(task, schema_version=schema_version)
        task["execution_model"] = model
        if model == LEGACY_MODEL:
            _validate_legacy_task(task, schema_version=schema_version)
        else:
            _validate_capability_task(task)
        for checkpoint in task["checkpoints"]:
            checkpoint_id = str(checkpoint["id"])
            if checkpoint_id in seen_checkpoints:
                raise CatalogError(f"检查点 id 重复: {checkpoint_id}")
            seen_checkpoints.add(checkpoint_id)
        normalized_tasks.append(task)
    result = dict(catalog)
    result["tasks"] = normalized_tasks
    return result


def load_catalog(path: Path | str | None = None) -> dict:
    catalog_path = resolve_catalog_path(path)
    try:
        payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise CatalogError(f"阶段二任务图不存在: {catalog_path}") from error
    except (OSError, json.JSONDecodeError) as error:
        raise CatalogError(f"无法读取阶段二任务图 {catalog_path}: {error}") from error
    return _validate_catalog(catalog_path, payload)
