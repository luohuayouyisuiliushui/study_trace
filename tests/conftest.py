"""全局测试副作用隔离。

有些测试只调用 ``validate_record`` 或通过 ``save_all`` 间接刷新摘要，
没有自己的数据 fixture。统一在每个测试周期间接管 storage/analyze 的
运行时路径，避免警告、锁和派生文件落到真实项目目录。测试进程也在
导入 study_trace 前绑定临时实践根，并拒绝访问真实实践目录。
"""

import os
import sys
import tempfile
from pathlib import Path
from typing import Iterable

import pytest


_TEST_WORKSPACE = tempfile.TemporaryDirectory(prefix="study_trace_pytest_work_")
_TEST_WORK_ROOT = Path(_TEST_WORKSPACE.name) / "work"
os.environ["STUDY_WORK_ROOT"] = str(_TEST_WORK_ROOT)

_REAL_WORK_ROOT = os.path.normcase(os.path.abspath(r"C:\VMs\Shared\work"))
_AUDITED_PATH_EVENTS = {
    "open",
    "os.chdir",
    "os.listdir",
    "os.mkdir",
    "os.remove",
    "os.rename",
    "os.replace",
    "os.rmdir",
    "os.scandir",
    "subprocess.Popen",
}


def _path_values(value: object) -> Iterable[str]:
    if isinstance(value, (str, bytes, os.PathLike)):
        yield os.fsdecode(value)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _path_values(item)


def _event_path_values(event: str, args: tuple[object, ...]) -> Iterable[str]:
    if event == "subprocess.Popen":
        selected = (
            args[1] if len(args) > 1 else (),
            args[2] if len(args) > 2 else None,
        )
    elif event in {"os.rename", "os.replace"}:
        selected = args[:2]
    else:
        selected = args[:1]
    yield from _path_values(selected)


def _reject_real_practice_access(event: str, args: tuple[object, ...]) -> None:
    """Fail before a test can read, write, or execute in the real work root."""
    if event not in _AUDITED_PATH_EVENTS and event not in {
        "os.access",
        "os.lstat",
        "os.stat",
    }:
        return
    for value in _event_path_values(event, args):
        if not value:
            continue
        candidate = os.path.normcase(os.path.abspath(value))
        if candidate == _REAL_WORK_ROOT or candidate.startswith(
            _REAL_WORK_ROOT + os.sep
        ):
            raise RuntimeError(
                f"测试禁止访问真实实践目录: {event}: {value}"
            )


sys.addaudithook(_reject_real_practice_access)

from study_trace import analyze, plan_progress, storage, syllabus


@pytest.fixture(autouse=True)
def isolate_storage_side_effects(tmp_path: Path, monkeypatch):
    old_base = storage._BASE
    old_public_base = storage.BASE
    old_data_dir = storage._DATA_DIR
    old_summary_file = analyze.SUMMARY_FILE
    old_plan_data_dir = plan_progress.DATA_DIR
    old_plan_file = plan_progress.PLAN_FILE

    storage.set_data_dir(tmp_path / "data")
    analyze.set_summary_file(tmp_path / "data" / "summary.json")
    plan_progress.DATA_DIR = tmp_path / "data"
    plan_progress.PLAN_FILE = plan_progress.DATA_DIR / "plan_v7.json"
    real_stat = os.stat
    real_lstat = os.lstat
    real_access = os.access

    def guarded_stat(path, *args, **kwargs):
        _reject_real_practice_access("os.stat", (path,))
        return real_stat(path, *args, **kwargs)

    def guarded_lstat(path, *args, **kwargs):
        _reject_real_practice_access("os.lstat", (path,))
        return real_lstat(path, *args, **kwargs)

    def guarded_access(path, *args, **kwargs):
        _reject_real_practice_access("os.access", (path,))
        return real_access(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", guarded_stat)
    monkeypatch.setattr(os, "lstat", guarded_lstat)
    monkeypatch.setattr(os, "access", guarded_access)
    syllabus.clear_plans_cache()
    monkeypatch.setattr(
        syllabus,
        "_request_assistant_json",
        lambda method, path, payload=None: {"plans": []}
        if path == "/study-trace/plans"
        else {},
    )
    try:
        yield
    finally:
        syllabus.clear_plans_cache()
        storage._BASE = old_base
        storage.BASE = old_public_base
        storage.set_data_dir(old_data_dir if old_data_dir else old_base / "data")
        analyze.set_summary_file(old_summary_file)
        plan_progress.DATA_DIR = old_plan_data_dir
        plan_progress.PLAN_FILE = old_plan_file
