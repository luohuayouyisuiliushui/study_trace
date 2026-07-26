"""全局测试副作用隔离。

有些测试只调用 ``validate_record`` 或通过 ``save_all`` 间接刷新摘要，
没有自己的数据 fixture。统一在每个测试周期间接管 storage/analyze 的
运行时路径，避免警告、锁和派生文件落到真实项目目录。
"""

from pathlib import Path

import pytest

from study_trace import analyze, plan_progress, status_md, storage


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
    monkeypatch.setenv("STATUS_MD_PATH", str(tmp_path / "STATUS.md"))
    status_md._STATUS_MD_CACHE.clear()
    try:
        yield
    finally:
        storage._BASE = old_base
        storage.BASE = old_public_base
        storage.set_data_dir(old_data_dir if old_data_dir else old_base / "data")
        analyze.set_summary_file(old_summary_file)
        plan_progress.DATA_DIR = old_plan_data_dir
        plan_progress.PLAN_FILE = old_plan_file
        status_md._STATUS_MD_CACHE.clear()
