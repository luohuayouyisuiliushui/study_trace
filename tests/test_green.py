from pathlib import Path

import pytest

from study_trace.green import (
    GreenEvidenceError,
    assess_green,
    parse_green_text,
    validate_task_binding,
)


VALID_GREEN = """schema: green-evidence-v1
command: ./verify.sh
exit_code: 0
prediction: join waits for the worker
observation: output order changed
  while the worker still completed
actual_result: three runs exited 0
conclusion: join controls reclamation, not print order
git_commit: abcdef1
verify_command: ./verify.sh
"""


def _task() -> dict:
    return {
        "workdir": "lab",
        "outputs": ["main.c", "evidence/cp01.txt", "evidence/cp02.txt"],
        "verify_command": "./verify.sh",
        "checkpoints": [
            {
                "id": "phase2-t0-01-cp01",
                "evidence": "evidence/cp01.txt",
                "evidence_schema": "green-evidence-v1",
            },
            {
                "id": "phase2-t0-01-cp02",
                "evidence": "evidence/cp02.txt",
                "evidence_schema": "green-evidence-v1",
            },
        ],
    }


def _write_green(tmp_path: Path, name: str = "cp01.txt", text: str = VALID_GREEN) -> Path:
    path = tmp_path / "lab" / "evidence" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_parse_green_text_supports_indented_continuation_lines():
    values = parse_green_text(VALID_GREEN)

    assert values["exit_code"] == "0"
    assert values["observation"] == "output order changed\nwhile the worker still completed"


def test_parse_green_text_rejects_duplicate_keys():
    with pytest.raises(GreenEvidenceError, match="重复字段.*command"):
        parse_green_text(VALID_GREEN + "command: make test\n")


@pytest.mark.parametrize(
    ("replacement", "expected_error"),
    [
        ("schema: green-evidence-v2", "schema"),
        ("exit_code: 9", "exit_code"),
    ],
)
def test_assess_green_fails_closed_for_invalid_hard_facts(
    tmp_path: Path,
    replacement: str,
    expected_error: str,
):
    original = "schema: green-evidence-v1" if replacement.startswith("schema") else "exit_code: 0"
    path = _write_green(tmp_path, text=VALID_GREEN.replace(original, replacement))

    result = assess_green(_task(), "phase2-t0-01-cp01", [str(path)], tmp_path)

    assert result["status"] == "needs_review"
    assert any(expected_error in error for error in result["errors"])


def test_assess_green_reports_missing_required_fields(tmp_path: Path):
    path = _write_green(tmp_path, text=VALID_GREEN.replace("prediction: join waits for the worker\n", ""))

    result = assess_green(_task(), "phase2-t0-01-cp01", [str(path)], tmp_path)

    assert result["status"] == "needs_review"
    assert result["missing_fields"] == ["prediction"]
    assert result["hard_facts"] == {"files_nonempty": True, "exit_code_zero": True}


def test_assess_green_rejects_evidence_owned_by_another_checkpoint(tmp_path: Path):
    path = _write_green(tmp_path, name="cp02.txt")

    result = assess_green(_task(), "phase2-t0-01-cp01", [str(path)], tmp_path)

    assert result["status"] == "needs_review"
    assert result["evidence_refs"] == []
    assert any("当前检查点" in error for error in result["errors"])


def test_assess_green_reports_missing_declared_file(tmp_path: Path):
    path = tmp_path / "lab" / "evidence" / "cp01.txt"

    result = assess_green(_task(), "phase2-t0-01-cp01", [str(path)], tmp_path)

    assert result["status"] == "needs_review"
    assert result["evidence_refs"] == [str(path.resolve())]
    assert result["hard_facts"] == {"files_nonempty": False, "exit_code_zero": False}
    assert any("不存在或为空" in error for error in result["errors"])


def test_assess_green_returns_stable_pass_shape_and_task_binding(tmp_path: Path):
    path = _write_green(tmp_path)

    result = assess_green(_task(), "phase2-t0-01-cp01", [str(path)], tmp_path)

    assert result == {
        "status": "pass",
        "schema": "green-evidence-v1",
        "evidence_refs": [str(path.resolve())],
        "hard_facts": {"files_nonempty": True, "exit_code_zero": True},
        "missing_fields": [],
        "errors": [],
        "values": parse_green_text(VALID_GREEN),
    }
    assert any("Git" in error for error in validate_task_binding(_task(), result, tmp_path))


def test_validate_task_binding_requires_matching_verify_command(tmp_path: Path):
    path = _write_green(tmp_path, text=VALID_GREEN.replace("verify_command: ./verify.sh", "verify_command: make test"))
    assessment = assess_green(_task(), "phase2-t0-01-cp01", [str(path)], tmp_path)

    errors = validate_task_binding(_task(), assessment, tmp_path)

    assert any("verify_command" in error for error in errors)
