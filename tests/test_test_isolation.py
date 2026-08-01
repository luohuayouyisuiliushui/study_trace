from __future__ import annotations

import os
from pathlib import Path

import pytest

from study_trace.workspace import DEFAULT_WORK_ROOT


REAL_WORK_ROOT = os.path.normcase(os.path.abspath(r"C:\VMs\Shared\work"))


def _normalized(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def test_test_process_default_workspace_is_not_the_real_practice_root():
    assert _normalized(DEFAULT_WORK_ROOT) != REAL_WORK_ROOT


def test_real_practice_access_guard_rejects_protected_paths():
    from conftest import _reject_real_practice_access

    with pytest.raises(RuntimeError, match="真实实践目录"):
        _reject_real_practice_access(
            "open",
            (r"C:\VMs\Shared\work\sentinel.txt", "r", 0),
        )


def test_real_practice_access_guard_allows_temporary_paths(tmp_path: Path):
    from conftest import _reject_real_practice_access

    _reject_real_practice_access("open", (tmp_path / "safe.txt", "w", 0))


def test_plan_progress_data_dir_respects_study_trace_data_dir(tmp_path, monkeypatch):
    import importlib

    from study_trace import plan_progress

    isolated = tmp_path / "isolated-data"
    monkeypatch.setenv("STUDY_TRACE_DATA_DIR", str(isolated))
    reloaded = importlib.reload(plan_progress)
    try:
        assert reloaded.PLAN_FILE == isolated / "plan_v7.json"
        reloaded.save_plan(reloaded.load_plan())
        assert (isolated / "plan_v7.json").is_file()
        assert not (tmp_path / "data" / "plan_v7.json").exists()
    finally:
        importlib.reload(plan_progress)


def test_gitignore_ignores_data_exports():
    root = Path(__file__).resolve().parents[1]
    text = (root / ".gitignore").read_text(encoding="utf-8", errors="replace")
    assert "data/exports/" in text
