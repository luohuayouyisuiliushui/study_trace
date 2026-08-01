"""Parse and deterministically assess structured Green evidence."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from study_trace.workspace import PracticeWorkspace, WorkspaceError


EVIDENCE_SCHEMA = "green-evidence-v1"
REQUIRED_FIELDS = (
    "command",
    "exit_code",
    "prediction",
    "observation",
    "actual_result",
    "conclusion",
)
MAX_EVIDENCE_CHARS = 65_536
_KEY = re.compile(r"[a-z][a-z0-9_]*")


class GreenEvidenceError(ValueError):
    """Structured Green evidence cannot be parsed unambiguously."""


def parse_green_text(text: str) -> dict[str, str]:
    """Parse a small key/value format with indented continuation lines."""
    if not isinstance(text, str):
        raise GreenEvidenceError("Green 证据必须是文本")

    values: dict[str, str] = {}
    current_key: str | None = None
    for line_number, raw_line in enumerate(text.lstrip("\ufeff").splitlines(), start=1):
        if not raw_line.strip():
            continue
        if raw_line[:1].isspace():
            if current_key is None:
                raise GreenEvidenceError(f"第 {line_number} 行续行没有所属字段")
            continuation = raw_line.strip()
            if continuation:
                values[current_key] = f"{values[current_key]}\n{continuation}"
            continue

        key, separator, value = raw_line.partition(":")
        key = key.strip().lower()
        if not separator or not _KEY.fullmatch(key):
            raise GreenEvidenceError(f"第 {line_number} 行不是有效的 key: value 字段")
        if key in values:
            raise GreenEvidenceError(f"重复字段: {key}")
        values[key] = value.strip()
        current_key = key
    return values


def _empty_assessment() -> dict:
    return {
        "status": "needs_review",
        "schema": EVIDENCE_SCHEMA,
        "evidence_refs": [],
        "hard_facts": {"files_nonempty": False, "exit_code_zero": False},
        "missing_fields": [],
        "errors": [],
        "values": {},
    }


def assess_green(
    task: dict,
    checkpoint_id: str,
    paths: list[str],
    work_root: Path | str,
) -> dict:
    """Assess allowlisted files without granting authority to prose or timestamps."""
    result = _empty_assessment()
    workspace = PracticeWorkspace(work_root)
    checkpoint = next(
        (
            item
            for item in task.get("checkpoints", [])
            if isinstance(item, dict) and item.get("id") == checkpoint_id
        ),
        None,
    )
    if checkpoint is None:
        result["errors"].append(f"任务不包含当前检查点: {checkpoint_id}")
        return result
    if checkpoint.get("evidence_schema") != EVIDENCE_SCHEMA:
        result["errors"].append(
            f"检查点 evidence_schema 必须是 {EVIDENCE_SCHEMA}"
        )
        return result

    try:
        evidence_refs = workspace.validate_declared_evidence(
            task,
            list(paths),
            checkpoint_id=checkpoint_id,
        )
    except (TypeError, WorkspaceError) as error:
        result["errors"].append(str(error))
        return result

    result["evidence_refs"] = evidence_refs
    nonempty = workspace.nonempty_green_paths(evidence_refs)
    files_nonempty = bool(evidence_refs) and len(nonempty) == len(evidence_refs)
    result["hard_facts"]["files_nonempty"] = files_nonempty
    if not files_nonempty:
        result["errors"].append("声明的 Green 证据文件不存在或为空")

    values: dict[str, str] = {}
    if files_nonempty:
        for path in nonempty:
            try:
                with path.open("r", encoding="utf-8", errors="replace") as handle:
                    parsed = parse_green_text(handle.read(MAX_EVIDENCE_CHARS + 1))
            except (OSError, GreenEvidenceError) as error:
                result["errors"].append(f"无法解析 Green 证据 {path}: {error}")
                continue
            if path.stat().st_size > MAX_EVIDENCE_CHARS or any(key in values for key in parsed):
                result["errors"].append(f"Green 证据过大或跨文件包含重复字段: {path}")
                continue
            values.update(parsed)

    result["values"] = values
    result["missing_fields"] = [
        field for field in REQUIRED_FIELDS if not values.get(field, "").strip()
    ]
    if values and values.get("schema") != EVIDENCE_SCHEMA:
        result["errors"].append(f"schema 必须是 {EVIDENCE_SCHEMA}")
    result["hard_facts"]["exit_code_zero"] = values.get("exit_code") == "0"
    if values and not result["hard_facts"]["exit_code_zero"]:
        result["errors"].append("exit_code 必须是 0")

    if (
        files_nonempty
        and not result["missing_fields"]
        and not result["errors"]
        and values.get("schema") == EVIDENCE_SCHEMA
        and result["hard_facts"]["exit_code_zero"]
    ):
        result["status"] = "pass"
    return result


def validate_task_binding(
    task: dict,
    assessment: dict,
    work_root: Path | str,
) -> list[str]:
    """Validate a real Git commit and the task's fixed verification command."""
    errors: list[str] = []
    values = assessment.get("values") if isinstance(assessment, dict) else None
    if assessment.get("status") != "pass" or not isinstance(values, dict):
        errors.append("Green assessment 必须先通过")
        return errors
    if not str(values.get("git_commit") or "").strip():
        errors.append("缺少 git_commit")
    expected = str(task.get("verify_command") or "").strip()
    actual = str(values.get("verify_command") or "").strip()
    if not expected or actual != expected:
        errors.append("verify_command 与任务目录合同不一致")
        return errors
    if expected != "./verify.sh":
        errors.append("只支持固定任务验证命令 ./verify.sh")
        return errors

    workspace = PracticeWorkspace(work_root)
    try:
        task_dir = workspace.task_dir(task)
    except WorkspaceError as error:
        errors.append(str(error))
        return errors
    try:
        repository = subprocess.run(
            ["git", "-C", str(task_dir), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        errors.append(f"Git 不可用: {error}")
        return errors
    if repository.returncode != 0:
        errors.append("任务目录不是 Git 仓库")
        return errors

    commit = str(values.get("git_commit") or "").strip()
    commit_check = subprocess.run(
        ["git", "-C", str(task_dir), "cat-file", "-e", f"{commit}^{{commit}}"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if commit_check.returncode != 0:
        errors.append(f"git_commit 不是仓库中的真实提交: {commit}")

    script = (task_dir / "verify.sh").resolve()
    try:
        script.relative_to(task_dir)
    except ValueError:
        errors.append("verify.sh 超出任务目录")
        return errors
    if not script.is_file():
        errors.append("任务目录缺少 verify.sh")
        return errors
    shell = shutil.which("bash") or shutil.which("sh")
    if shell is None:
        errors.append("无法找到 bash/sh 来运行 ./verify.sh")
        return errors
    try:
        verification = subprocess.run(
            [shell, "./verify.sh"],
            cwd=task_dir,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        errors.append(f"./verify.sh 无法完成: {error}")
        return errors
    if verification.returncode != 0:
        errors.append(f"./verify.sh 退出码为 {verification.returncode}")
    return errors


def verify_task(
    task: dict,
    checkpoint_id: str,
    paths: list[str],
    work_root: Path | str,
) -> dict:
    """Return one read-only Green result, adding Git binding for the final checkpoint."""
    result = assess_green(task, checkpoint_id, paths, work_root)
    checkpoints = [
        item for item in task.get("checkpoints", []) if isinstance(item, dict)
    ]
    binding_required = bool(checkpoints) and checkpoints[-1].get("id") == checkpoint_id
    binding_errors = (
        validate_task_binding(task, result, work_root) if binding_required else []
    )
    values = result.get("values", {})
    result["task_binding"] = {
        "required": binding_required,
        "git_commit": str(values.get("git_commit") or ""),
        "verify_command": str(values.get("verify_command") or ""),
        "errors": binding_errors,
    }
    if binding_errors:
        result["status"] = "needs_review"
        result["errors"].extend(f"任务绑定: {error}" for error in binding_errors)
    return result
