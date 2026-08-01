from pathlib import Path

import pytest

from study_trace.workspace import PracticeWorkspace, WorkspaceError


def _task(workdir: str = "~/work/lab", outputs: list[str] | None = None) -> dict:
    return {
        "workdir": workdir,
        "outputs": outputs or ["main.c", "evidence/run.txt"],
    }


@pytest.mark.parametrize(
    ("workdir", "relative"),
    [
        ("~/work", "."),
        ("~/work/lab", "lab"),
        ("lab", "lab"),
    ],
)
def test_task_dir_uses_one_mapping_for_supported_catalog_paths(
    tmp_path: Path, workdir: str, relative: str
):
    workspace = PracticeWorkspace(tmp_path)
    assert workspace.task_dir(_task(workdir)) == (tmp_path / relative).resolve()


def test_absolute_task_dir_must_stay_inside_root(tmp_path: Path):
    workspace = PracticeWorkspace(tmp_path / "root")
    with pytest.raises(WorkspaceError, match="超出实践工作区"):
        workspace.task_dir(_task(str(tmp_path / "outside")))


def test_output_paths_reject_absolute_and_parent_escape(tmp_path: Path):
    workspace = PracticeWorkspace(tmp_path)
    with pytest.raises(WorkspaceError, match="相对路径"):
        workspace.output_paths(_task(outputs=[str(tmp_path / "absolute.txt")]))
    with pytest.raises(WorkspaceError, match="超出实践工作区"):
        workspace.output_paths(_task(outputs=["../outside.txt"]))


def test_collect_outputs_and_green_share_the_same_scope(tmp_path: Path):
    workspace = PracticeWorkspace(tmp_path)
    task = _task()
    source = tmp_path / "lab" / "main.c"
    green = tmp_path / "lab" / "evidence" / "run.txt"
    green.parent.mkdir(parents=True)
    source.write_text("source", encoding="utf-8")
    green.write_text("exit=0", encoding="utf-8")

    outputs = workspace.collect_outputs(task)

    assert [item["green"] for item in outputs] == [False, True]
    assert workspace.has_nonempty_green([str(source)]) is False
    assert workspace.has_nonempty_green([str(green)]) is True


def test_collect_outputs_reads_only_a_bounded_prefix(tmp_path: Path, monkeypatch):
    workspace = PracticeWorkspace(tmp_path)
    green = tmp_path / "lab" / "evidence" / "run.txt"
    green.parent.mkdir(parents=True)
    green.write_text("x" * 10000, encoding="utf-8")
    monkeypatch.setattr(
        Path,
        "read_text",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("whole-file read")),
    )

    outputs = workspace.collect_outputs(_task(outputs=["evidence/run.txt"]))

    assert outputs[0]["snippet"] == "x" * 4000
