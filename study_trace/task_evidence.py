"""Collect hard local facts for one task-capability attempt."""

from __future__ import annotations

import datetime as dt
import hashlib
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from study_trace.workspace import PracticeWorkspace, WorkspaceError


EVIDENCE_SCHEMA = "task-evidence-v2"
CAPABILITY_MODEL = "task-capability-v1"
MAX_CAPTURE_CHARS = 65_536
Runner = Callable[..., subprocess.CompletedProcess[str]]


class TaskEvidenceError(RuntimeError):
    """A task evidence snapshot cannot be collected within its trust boundary."""


def _run(argv: list[str], cwd: Path, runner: Runner) -> subprocess.CompletedProcess[str]:
    try:
        return runner(
            argv,
            cwd=cwd,
            text=True,
            capture_output=True,
            timeout=120,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise TaskEvidenceError(f"命令执行失败: {argv[0]}: {error}") from error


def _checked_stdout(
    argv: list[str],
    cwd: Path,
    runner: Runner,
    *,
    label: str,
) -> str:
    result = _run(argv, cwd, runner)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise TaskEvidenceError(f"{label}失败: {detail or result.returncode}")
    value = result.stdout.strip()
    if not value:
        raise TaskEvidenceError(f"{label}没有返回结果")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_blob(
    repo: Path,
    path: Path,
    runner: Runner,
) -> tuple[str, str, bool]:
    try:
        relative = path.relative_to(repo).as_posix()
    except ValueError as error:
        raise TaskEvidenceError(f"Git blob 文件不属于当前仓库: {path}") from error
    tree = _checked_stdout(
        ["git", "ls-tree", "HEAD", "--", relative],
        repo,
        runner,
        label=f"读取 Git blob {relative}",
    )
    first = tree.splitlines()[0]
    metadata, separator, listed_path = first.partition("\t")
    parts = metadata.split()
    if not separator or len(parts) != 3 or parts[1] != "blob" or listed_path != relative:
        raise TaskEvidenceError(f"Git blob 记录无效: {relative}")
    committed = parts[2]
    working = _checked_stdout(
        ["git", "hash-object", "--", relative],
        repo,
        runner,
        label=f"计算 Git blob {relative}",
    ).splitlines()[0]
    return committed, working, committed == working


def _validate_identity(task: dict, action: dict, session: dict) -> None:
    action_id = str(action.get("action_id") or "")
    if action.get("execution_model") != CAPABILITY_MODEL:
        raise TaskEvidenceError("任务证据只接受 task-capability-v1 动作")
    if not action_id:
        raise TaskEvidenceError("当前动作缺少 action_id")
    if session.get("state") != "stopped":
        raise TaskEvidenceError("任务证据需要 stopped 计时会话")
    if session.get("task_id") != task.get("id"):
        raise TaskEvidenceError("计时会话 task_id 与当前任务不一致")
    if session.get("action_id") != action_id:
        raise TaskEvidenceError("计时会话 action_id 与当前动作不一致")
    if session.get("execution_model") != CAPABILITY_MODEL:
        raise TaskEvidenceError("计时会话 execution_model 与当前动作不一致")


def collect_task_evidence(
    task: dict,
    action: dict,
    work_root: Path | str,
    session: dict,
    runner: Runner | None = None,
) -> dict:
    """Recompute verifier, file, Git, and timer facts for one capability action."""
    actual_runner = runner or subprocess.run
    _validate_identity(task, action, session)
    workspace = PracticeWorkspace(work_root)
    gate = task.get("capability_gate")
    if not isinstance(gate, dict):
        raise TaskEvidenceError("任务缺少 capability_gate")
    required_outputs = gate.get("required_outputs")
    evidence_file = str(gate.get("evidence_file") or "")
    if not isinstance(required_outputs, list) or not required_outputs or not evidence_file:
        raise TaskEvidenceError("任务 capability_gate 缺少证据文件或必需产物")

    try:
        task_dir = workspace.task_dir(task)
        evidence_path = workspace.declared_output_path(task, evidence_file)
        required = [
            (str(value).replace("\\", "/"), workspace.declared_output_path(task, value))
            for value in required_outputs
        ]
        verify_path = workspace.task_relative_path(task, "verify.sh", label="verifier")
    except WorkspaceError as error:
        raise TaskEvidenceError(str(error)) from error
    if not task_dir.is_dir():
        raise TaskEvidenceError(f"任务目录不存在: {task_dir}")
    if not verify_path.is_file():
        raise TaskEvidenceError(f"任务目录缺少 verifier: {verify_path}")

    repo_text = _checked_stdout(
        ["git", "rev-parse", "--show-toplevel"],
        task_dir,
        actual_runner,
        label="定位 Git 仓库",
    )
    repo = Path(repo_text.splitlines()[0]).resolve()
    try:
        repo.relative_to(workspace.root)
        task_dir.relative_to(repo)
    except ValueError as error:
        raise TaskEvidenceError(f"Git 仓库超出实践工作区: {repo}") from error
    commit = _checked_stdout(
        ["git", "rev-parse", "HEAD"],
        repo,
        actual_runner,
        label="读取 Git commit",
    ).splitlines()[0]

    files: list[dict] = []
    for relative, path in required:
        if not path.is_file() or path.stat().st_size <= 0:
            raise TaskEvidenceError(f"必需产物不存在或为空: {relative}")
        committed_blob, working_blob, matches = _git_blob(repo, path, actual_runner)
        if not matches:
            raise TaskEvidenceError(f"Git blob 与当前必需产物不一致: {relative}")
        files.append(
            {
                "path": relative,
                "size": path.stat().st_size,
                "sha256": _sha256(path),
                "git_blob": committed_blob,
                "working_tree_blob": working_blob,
                "git_blob_matches": True,
            }
        )

    errors: list[str] = []
    evidence_exists = evidence_path.is_file() and evidence_path.stat().st_size > 0
    if not evidence_exists:
        errors.append("任务级证据文件不存在或为空")
    files.append(
        {
            "path": evidence_file.replace("\\", "/"),
            "size": evidence_path.stat().st_size if evidence_path.is_file() else 0,
            "sha256": _sha256(evidence_path) if evidence_path.is_file() else "",
            "git_blob_matches": None,
        }
    )

    # verifier 必须已提交到当前 commit 且工作树与 HEAD 一致。
    _verify_committed, _verify_working, verify_matches = _git_blob(
        repo, verify_path, actual_runner
    )
    if not verify_matches:
        raise TaskEvidenceError("verifier 未绑定当前 Git commit")

    shell = shutil.which("bash") or shutil.which("sh")
    if shell is None:
        raise TaskEvidenceError("无法找到 bash/sh 来运行 ./verify.sh")
    verifier_argv = [shell, str(task.get("verify_command") or "./verify.sh")]
    required_runs = gate.get("required_runs")
    if (
        isinstance(required_runs, bool)
        or not isinstance(required_runs, int)
        or required_runs < 1
    ):
        required_runs = 1
    runs: list[dict] = []
    for _run_index in range(required_runs):
        verification = _run(verifier_argv, task_dir, actual_runner)
        runs.append(
            {
                "exit_code": verification.returncode,
                "stdout": (verification.stdout or "")[:MAX_CAPTURE_CHARS],
                "stderr": (verification.stderr or "")[:MAX_CAPTURE_CHARS],
            }
        )
    exit_code = 0
    for run in runs:
        if run["exit_code"] != 0:
            exit_code = run["exit_code"]
            break
    if exit_code != 0:
        errors.append(f"verifier 退出码为 {exit_code}")
    verifier = {
        "argv": verifier_argv,
        "cwd": str(task_dir),
        "exit_code": exit_code,
        "stdout": "\n".join(run["stdout"] for run in runs)[:MAX_CAPTURE_CHARS],
        "stderr": "\n".join(run["stderr"] for run in runs)[:MAX_CAPTURE_CHARS],
        "required_runs": required_runs,
        "runs": runs,
    }
    return {
        "schema": EVIDENCE_SCHEMA,
        "collected_at": dt.datetime.now().astimezone().isoformat(),
        "task_id": str(task.get("id") or ""),
        "task_revision": task.get("revision"),
        "catalog_revision": str(action.get("catalog_revision") or ""),
        "action_id": str(action.get("action_id") or ""),
        "focus_step_id": str(
            (action.get("focus_step") or {}).get("id")
            if isinstance(action.get("focus_step"), dict)
            else action.get("focus_step_id") or ""
        ),
        "verifier": verifier,
        "files": files,
        "git_binding": {"repository": str(repo), "commit": commit},
        "timer_session": dict(session),
        "evidence_refs": [str(evidence_path)],
        "errors": errors,
        "practice_passed": evidence_exists and exit_code == 0,
    }
