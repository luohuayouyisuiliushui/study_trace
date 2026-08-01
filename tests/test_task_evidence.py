from __future__ import annotations

import datetime as dt
import os
import subprocess
from pathlib import Path

import pytest

from study_trace import task_evidence


def init_capability_repository(work_root: Path) -> tuple[Path, str]:
    repo = work_root / "lab"
    evidence = repo / "evidence" / "phase2-t0-01.txt"
    evidence.parent.mkdir(parents=True)
    (repo / "create-and-join.c").write_text(
        "int main(void) { return 0; }\n", encoding="utf-8"
    )
    (repo / "verify.sh").write_text(
        "#!/usr/bin/env bash\nprintf 'strict build and three runs passed\\n'\n",
        encoding="utf-8",
        newline="\n",
    )
    evidence.write_text("prediction and observation\n", encoding="utf-8")
    for args in (
        ["git", "init"],
        ["git", "config", "user.email", "tests@example.com"],
        ["git", "config", "user.name", "Tests"],
        ["git", "add", "create-and-join.c", "verify.sh"],
        ["git", "commit", "-m", "capability implementation"],
    ):
        subprocess.run(args, cwd=repo, check=True, capture_output=True, text=True)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return repo, commit


def capability_task() -> dict:
    return {
        "id": "phase2-t0-01",
        "revision": 2,
        "title": "最小线程生命周期",
        "goal": "独立创建线程并由主线程 join",
        "workdir": "~/work/lab",
        "execution_model": "task-capability-v1",
        "outputs": [
            "create-and-join.c",
            "verify.sh",
            "evidence/phase2-t0-01.txt",
        ],
        "verify_command": "./verify.sh",
        "capability_gate": {
            "practice_challenge": "闭卷重写并严格运行三次",
            "evidence_file": "evidence/phase2-t0-01.txt",
            "required_outputs": ["create-and-join.c"],
            "required_runs": 3,
        },
    }


def capability_action(task: dict | None = None) -> dict:
    actual = task or capability_task()
    return {
        "task_id": actual["id"],
        "action_id": "task:phase2-t0-01:r2:capability-gate",
        "execution_model": "task-capability-v1",
        "focus_step": {"id": "phase2-t0-01-cp04"},
        "catalog_revision": "phase2-pilot.1",
    }


def stopped_capability_session(action: dict | None = None) -> dict:
    actual = action or capability_action()
    return {
        "session_id": "session-t0-01",
        "task_id": actual["task_id"],
        "action_id": actual["action_id"],
        "execution_model": "task-capability-v1",
        "focus_step_id": "phase2-t0-01-cp04",
        "state": "stopped",
        "elapsed_seconds": 1200,
        "started_at": dt.datetime(2026, 8, 1, tzinfo=dt.timezone.utc).isoformat(),
        "ended_at": dt.datetime(2026, 8, 1, 0, 20, tzinfo=dt.timezone.utc).isoformat(),
    }


def test_task_snapshot_captures_local_facts_and_commit_blob(tmp_path: Path):
    _repo, commit = init_capability_repository(tmp_path)
    task = capability_task()
    action = capability_action(task)

    snapshot = task_evidence.collect_task_evidence(
        task, action, tmp_path, stopped_capability_session(action)
    )

    assert snapshot["schema"] == "task-evidence-v2"
    assert snapshot["verifier"]["exit_code"] == 0
    assert snapshot["verifier"]["argv"][-1] == "./verify.sh"
    source = next(item for item in snapshot["files"] if item["path"] == "create-and-join.c")
    assert source["sha256"]
    assert source["git_blob_matches"] is True
    assert snapshot["git_binding"]["commit"] == commit
    assert snapshot["timer_session"]["action_id"] == action["action_id"]
    assert snapshot["practice_passed"] is True


def test_task_snapshot_rejects_changed_required_git_blob(tmp_path: Path):
    repo, _commit = init_capability_repository(tmp_path)
    (repo / "create-and-join.c").write_text("changed\n", encoding="utf-8")

    with pytest.raises(task_evidence.TaskEvidenceError, match="Git blob"):
        task_evidence.collect_task_evidence(
            capability_task(),
            capability_action(),
            tmp_path,
            stopped_capability_session(),
        )


def test_task_snapshot_rejects_symlink_escape(tmp_path: Path):
    repo, _commit = init_capability_repository(tmp_path)
    outside = tmp_path.parent / f"{tmp_path.name}-outside-evidence.txt"
    outside.write_text("outside\n", encoding="utf-8")
    evidence = repo / "evidence" / "phase2-t0-01.txt"
    evidence.unlink()
    try:
        evidence.symlink_to(outside)
    except OSError as error:
        pytest.skip(f"symlinks unavailable: {error}")

    with pytest.raises(task_evidence.TaskEvidenceError, match="超出"):
        task_evidence.collect_task_evidence(
            capability_task(),
            capability_action(),
            tmp_path,
            stopped_capability_session(),
        )
    if os.path.lexists(outside):
        outside.unlink()


def test_failed_verifier_is_captured_without_granting_practice(tmp_path: Path):
    repo, _commit = init_capability_repository(tmp_path)
    (repo / "verify.sh").write_text(
        "#!/usr/bin/env bash\nprintf 'failed run\\n' >&2\nexit 7\n",
        encoding="utf-8",
        newline="\n",
    )
    for args in (
        ["git", "add", "verify.sh"],
        ["git", "commit", "-m", "flaky verifier"],
    ):
        subprocess.run(args, cwd=repo, check=True, capture_output=True, text=True)

    snapshot = task_evidence.collect_task_evidence(
        capability_task(),
        capability_action(),
        tmp_path,
        stopped_capability_session(),
    )

    assert snapshot["verifier"]["exit_code"] == 7
    assert "failed run" in snapshot["verifier"]["stderr"]
    assert snapshot["practice_passed"] is False


def test_verifier_must_be_bound_to_the_committed_git_blob(tmp_path: Path):
    repo, _commit = init_capability_repository(tmp_path)
    (repo / "verify.sh").write_text(
        "#!/usr/bin/env bash\nprintf 'uncommitted verifier\\n'\n",
        encoding="utf-8",
        newline="\n",
    )

    with pytest.raises(task_evidence.TaskEvidenceError, match="verifier"):
        task_evidence.collect_task_evidence(
            capability_task(),
            capability_action(),
            tmp_path,
            stopped_capability_session(),
        )


def test_verifier_runs_required_runs_and_aggregates_outputs(tmp_path: Path):
    repo, _commit = init_capability_repository(tmp_path)
    task = capability_task()
    action = capability_action(task)
    calls: list[list[str]] = []

    def counting_runner(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.run(argv, **kwargs)

    snapshot = task_evidence.collect_task_evidence(
        task, action, tmp_path, stopped_capability_session(action),
        runner=counting_runner,
    )

    verify_calls = [
        argv
        for argv in calls
        if argv
        and os.path.basename(str(argv[0])).lower().startswith(("bash", "sh"))
        and str(argv[-1]).endswith("verify.sh")
    ]
    assert len(verify_calls) == task["capability_gate"]["required_runs"] == 3
    assert snapshot["verifier"]["required_runs"] == 3
    assert len(snapshot["verifier"]["runs"]) == 3
    assert all(run["exit_code"] == 0 for run in snapshot["verifier"]["runs"])
    assert snapshot["verifier"]["stdout"].count("three runs passed") == 3
    assert snapshot["verifier"]["exit_code"] == 0
    assert snapshot["practice_passed"] is True


def test_verifier_aggregate_fails_when_any_run_fails(tmp_path: Path):
    repo, _commit = init_capability_repository(tmp_path)
    (repo / "verify.sh").write_text(
        "#!/usr/bin/env bash\nprintf 'flaky\\n'\nexit 5\n",
        encoding="utf-8",
        newline="\n",
    )
    for args in (
        ["git", "add", "verify.sh"],
        ["git", "commit", "-m", "flaky verifier"],
    ):
        subprocess.run(args, cwd=repo, check=True, capture_output=True, text=True)

    snapshot = task_evidence.collect_task_evidence(
        capability_task(),
        capability_action(),
        tmp_path,
        stopped_capability_session(),
    )

    assert snapshot["verifier"]["exit_code"] != 0
    assert len(snapshot["verifier"]["runs"]) == 3


def test_practice_does_not_pass_when_an_earlier_verifier_run_failed(tmp_path: Path):
    _repo, _commit = init_capability_repository(tmp_path)
    attempts = 0

    def flaky_runner(argv, **kwargs):
        nonlocal attempts
        if argv and Path(argv[0]).name.lower() in {"bash", "bash.exe", "sh", "sh.exe"}:
            attempts += 1
            if attempts == 1:
                return subprocess.CompletedProcess(argv, 7, "first run failed\n", "")
        return subprocess.run(argv, **kwargs)

    snapshot = task_evidence.collect_task_evidence(
        capability_task(),
        capability_action(),
        tmp_path,
        stopped_capability_session(),
        runner=flaky_runner,
    )

    assert attempts == 3
    assert snapshot["verifier"]["exit_code"] == 7
    assert snapshot["practice_passed"] is False
    assert any(run["exit_code"] != 0 for run in snapshot["verifier"]["runs"])
    assert snapshot["practice_passed"] is False


def test_task_snapshot_requires_matching_stopped_action_timer(tmp_path: Path):
    init_capability_repository(tmp_path)
    session = stopped_capability_session()
    session["action_id"] = "stale-action"

    with pytest.raises(task_evidence.TaskEvidenceError, match="action_id"):
        task_evidence.collect_task_evidence(
            capability_task(), capability_action(), tmp_path, session
        )
