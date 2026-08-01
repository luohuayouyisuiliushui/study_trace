import json
import subprocess
from pathlib import Path

import pytest

from study_trace.green import verify_task


def _run(*args: str, cwd: Path) -> str:
    result = subprocess.run(
        list(args),
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def _task(*, checkpoints: int = 1) -> dict:
    return {
        "id": "phase2-t0-01",
        "workdir": "lab",
        "outputs": ["verify.sh", *[f"evidence/cp{index:02d}.txt" for index in range(1, checkpoints + 1)]],
        "verify_command": "./verify.sh",
        "checkpoints": [
            {
                "id": f"phase2-t0-01-cp{index:02d}",
                "evidence": f"evidence/cp{index:02d}.txt",
                "evidence_schema": "green-evidence-v1",
            }
            for index in range(1, checkpoints + 1)
        ],
    }


def _green_text(commit: str, *, verify_command: str = "./verify.sh") -> str:
    return f"""schema: green-evidence-v1
command: ./verify.sh
exit_code: 0
prediction: verification succeeds
observation: verification ran
actual_result: command exited zero
conclusion: current task passes its verifier
git_commit: {commit}
verify_command: {verify_command}
"""


def _repository(tmp_path: Path, *, verify_exit: int = 0) -> tuple[Path, str, Path]:
    repo = tmp_path / "lab"
    evidence = repo / "evidence" / "cp01.txt"
    evidence.parent.mkdir(parents=True)
    script = repo / "verify.sh"
    script.write_text(f"#!/usr/bin/env bash\nexit {verify_exit}\n", encoding="utf-8", newline="\n")
    (repo / "main.c").write_text("int main(void) { return 0; }\n", encoding="utf-8")
    _run("git", "init", cwd=repo)
    _run("git", "config", "user.email", "tests@example.com", cwd=repo)
    _run("git", "config", "user.name", "Tests", cwd=repo)
    _run("git", "add", "verify.sh", "main.c", cwd=repo)
    _run("git", "commit", "-m", "task implementation", cwd=repo)
    commit = _run("git", "rev-parse", "HEAD", cwd=repo)
    evidence.write_text(_green_text(commit), encoding="utf-8")
    return repo, commit, evidence


def test_final_checkpoint_requires_real_commit_and_passing_verify_script(tmp_path: Path):
    _repo, commit, evidence = _repository(tmp_path)

    result = verify_task(
        _task(), "phase2-t0-01-cp01", [str(evidence)], tmp_path
    )

    assert result["status"] == "pass"
    assert result["task_binding"] == {
        "required": True,
        "git_commit": commit,
        "verify_command": "./verify.sh",
        "errors": [],
    }


@pytest.mark.parametrize("failure", ["unknown_commit", "nonzero_verify", "mismatched_command"])
def test_final_checkpoint_binding_fails_closed(tmp_path: Path, failure: str):
    repo, _commit, evidence = _repository(tmp_path)
    if failure == "unknown_commit":
        evidence.write_text(_green_text("deadbeef"), encoding="utf-8")
    elif failure == "nonzero_verify":
        (repo / "verify.sh").write_text("#!/usr/bin/env bash\nexit 7\n", encoding="utf-8", newline="\n")
    else:
        evidence.write_text(_green_text(_commit, verify_command="make test"), encoding="utf-8")

    result = verify_task(
        _task(), "phase2-t0-01-cp01", [str(evidence)], tmp_path
    )

    assert result["status"] == "needs_review"
    assert result["task_binding"]["errors"]


def test_final_checkpoint_requires_a_git_repository(tmp_path: Path):
    evidence = tmp_path / "lab" / "evidence" / "cp01.txt"
    evidence.parent.mkdir(parents=True)
    evidence.write_text(_green_text("abcdef1"), encoding="utf-8")

    result = verify_task(
        _task(), "phase2-t0-01-cp01", [str(evidence)], tmp_path
    )

    assert result["status"] == "needs_review"
    assert any("Git" in error for error in result["task_binding"]["errors"])


def test_nonfinal_checkpoint_does_not_require_task_binding(tmp_path: Path):
    task = _task(checkpoints=2)
    evidence = tmp_path / "lab" / "evidence" / "cp01.txt"
    evidence.parent.mkdir(parents=True)
    evidence.write_text(_green_text("not-yet-required"), encoding="utf-8")

    result = verify_task(task, "phase2-t0-01-cp01", [str(evidence)], tmp_path)

    assert result["status"] == "pass"
    assert result["task_binding"]["required"] is False


def test_verify_cli_dispatches_as_a_top_level_read_only_command(monkeypatch):
    import study_trace.__main__ as cli

    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_cmd_verify", lambda argv: calls.append(list(argv)))

    cli.main(["verify", "--format", "json"])

    assert calls == [["--format", "json"]]
