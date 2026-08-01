"""测试 study_trace.storage 模块"""
import json
import datetime
import os
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from study_trace import storage


# ──  fixture ────────────────────────────────────────────

@pytest.fixture
def temp_data(tmp_path: Path):
    """临时目录替代数据目录，隔离测试"""
    old_base = storage._BASE
    storage._BASE = tmp_path
    storage.BASE = tmp_path
    old_data_dir = storage._DATA_DIR
    storage.set_data_dir(tmp_path / "data")
    storage.MARKER_FILE = tmp_path / ".reasonix" / "pending-checkin.json"
    old_error_log = storage.ERROR_LOG_FILE
    storage.ERROR_LOG_FILE = tmp_path / ".reasonix" / "summary-error.log"
    # 确保 .reasonix 目录存在（测试写入 error log 需要）
    (tmp_path / ".reasonix").mkdir(parents=True, exist_ok=True)
    yield tmp_path
    # 恢复
    storage._BASE = old_base
    storage.BASE = old_base
    storage.set_data_dir(old_data_dir if old_data_dir else old_base / "data")
    storage.MARKER_FILE = old_base / ".reasonix" / "pending-checkin.json"
    storage.ERROR_LOG_FILE = old_error_log


def _make_record(date: str, **overrides) -> dict:
    r = {
        "type": "study", "duration_hours": 2.0, "blocks": [1],
        "content": "test", "category": "编码", "stuck_point": "无",
        "next_start": "", "rest_reason": "", "notes": "",
        "date": date, "weekday": "周一", "created_at": f"{date} 10:00:00",
    }
    r.update(overrides)
    return r


def test_runtime_paths_follow_test_data_dir(temp_data):
    """数据目录切换时，系统日志和写锁也必须离开真实项目目录。"""
    from study_trace import dashboard, profile

    assert storage.LOG_DIR == temp_data / "logs"
    assert storage._SYSTEM_LOG_FILE == temp_data / "logs" / "system.log"
    assert storage._LOCK_FILE == temp_data / "data" / ".write.lock"
    assert profile.PROFILE_STATE_FILE == temp_data / ".reasonix" / "profile-state.json"


def test_explicit_profile_state_file_survives_data_dir_change(temp_data, tmp_path, monkeypatch):
    """手动注入的画像文件不应被 storage.set_data_dir 覆盖。"""
    from study_trace import profile

    custom_state = tmp_path / "custom-profile-state.json"
    monkeypatch.setattr(profile, "PROFILE_STATE_FILE", custom_state)
    storage.set_data_dir(tmp_path / "other-data")
    assert profile.PROFILE_STATE_FILE == custom_state


def test_optional_calibration_fields_are_valid(temp_data):
    record = _make_record("2026-07-21",
        v7_task_ref="phase1-week1",
        estimate_minutes=150,
        outcome="partial",
        variance_reason="调试比预想久",
    )
    assert storage.validate_record(record) == []
    storage.save_all([record])
    assert storage.load_all()[0]["estimate_minutes"] == 150


def test_invalid_calibration_fields_are_reported():
    issues = storage.validate_record(_make_record("2026-07-21",
        estimate_minutes=-1,
        outcome="unknown",
        v7_task_ref=123,
    ))
    assert any("estimate_minutes" in issue for issue in issues)
    assert any("outcome" in issue for issue in issues)
    assert any("v7_task_ref" in issue for issue in issues)


def test_optional_task_mode_and_support_level_are_valid(temp_data):
    record = _make_record("2026-07-22",
        task_mode="挑战",
        support_level="查文档",
    )
    assert storage.validate_record(record) == []
    storage.save_all([record])
    assert storage.load_all()[0]["task_mode"] == "挑战"
    assert storage.load_all()[0]["support_level"] == "查文档"


def test_invalid_task_mode_is_reported():
    issues = storage.validate_record(_make_record("2026-07-22",
        task_mode="不可能",
        support_level="独立",
    ))
    assert any("task_mode" in issue for issue in issues)


def test_invalid_support_level_is_reported():
    issues = storage.validate_record(_make_record("2026-07-22",
        support_level="做梦",
    ))
    assert any("support_level" in issue for issue in issues)


def test_environment_data_dir_override(monkeypatch, tmp_path):
    old_data_dir = storage._DATA_DIR
    old_base = storage._BASE
    env_data_dir = tmp_path / "env-data"
    monkeypatch.setenv("STUDY_TRACE_DATA_DIR", str(env_data_dir))
    try:
        storage.set_data_dir(None)
        assert storage.DATA_DIR == env_data_dir
        assert storage._SYSTEM_LOG_FILE == tmp_path / "logs" / "system.log"
        from study_trace import analyze
        assert analyze.SUMMARY_FILE == env_data_dir / "summary.json"
    finally:
        monkeypatch.delenv("STUDY_TRACE_DATA_DIR", raising=False)
        storage._BASE = old_base
        storage.set_data_dir(old_data_dir if old_data_dir else old_base / "data")


# ── atomic_write ────────────────────────────────────────

class TestAtomicWrite:
    def test_writes_content(self, temp_data):
        f = temp_data / "test.json"
        storage.atomic_write(f, '{"ok": true}')
        assert json.loads(f.read_text(encoding="utf-8")) == {"ok": True}

    def test_tmp_file_cleaned_up(self, temp_data):
        f = temp_data / "test.json"
        storage.atomic_write(f, "data")
        # tmp 文件名包含 pid，模糊匹配
        tmp_files = list(temp_data.glob("*.tmp*"))
        assert len(tmp_files) == 0, f"tmp files remain: {tmp_files}"

    def test_retries_transient_replace_failure(self, temp_data, monkeypatch):
        target = temp_data / "retry.json"
        original_replace = Path.replace
        attempts = 0

        def flaky_replace(source, destination):
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise PermissionError("sharing violation")
            return original_replace(source, destination)

        monkeypatch.setattr(Path, "replace", flaky_replace)
        monkeypatch.setattr(storage.time, "sleep", lambda _seconds: None)

        storage.atomic_write(target, '{"ok": true}')

        assert attempts == 3
        assert json.loads(target.read_text(encoding="utf-8")) == {"ok": True}

    def test_removes_tmp_after_replace_retries_are_exhausted(self, temp_data, monkeypatch):
        target = temp_data / "blocked.json"
        monkeypatch.setattr(
            Path,
            "replace",
            lambda _source, _destination: (_ for _ in ()).throw(
                PermissionError("sharing violation")
            ),
        )
        monkeypatch.setattr(storage.time, "sleep", lambda _seconds: None)

        with pytest.raises(PermissionError, match="sharing violation"):
            storage.atomic_write(target, "data")

        assert list(temp_data.glob("*.tmp*")) == []


class TestWriteLock:
    def test_writes_owner_metadata_and_releases_handle(self, temp_data):
        handle = storage._acquire_write_lock()
        handle.seek(1)
        metadata = json.loads(handle.read().decode("ascii"))

        assert metadata["pid"] == os.getpid()
        assert handle.closed is False

        storage._release_write_lock(handle)
        assert handle.closed is True

    def test_second_holder_times_out_without_disturbing_first(
        self, temp_data, monkeypatch
    ):
        first = storage._acquire_write_lock()
        monkeypatch.setattr(storage, "_LOCK_TIMEOUT", 0.02)
        monkeypatch.setattr(storage, "_LOCK_POLL_INTERVAL", 0.001)
        try:
            with pytest.raises(RuntimeError, match="无法获取写入锁"):
                storage._acquire_write_lock()
            assert first.closed is False
        finally:
            storage._release_write_lock(first)

    def test_process_crash_releases_native_lock(self, temp_data):
        env = os.environ.copy()
        env["STUDY_TRACE_DATA_DIR"] = str(storage.DATA_DIR)
        script = (
            "import os; "
            "from study_trace import storage; "
            "storage._acquire_write_lock(); "
            "os._exit(0)"
        )
        subprocess.run(
            [sys.executable, "-c", script],
            cwd=Path(__file__).parents[1],
            env=env,
            check=True,
            timeout=10,
        )

        handle = storage._acquire_write_lock()
        storage._release_write_lock(handle)


# ── load_all / .bak 自动恢复 ────────────────────────────

class TestLoadAll:
    def test_file_not_exists(self, temp_data):
        assert storage.load_all() == []

    def test_empty_file(self, temp_data):
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        storage.DATA_FILE.write_text('{"version": 1, "records": []}', encoding="utf-8")
        assert storage.load_all() == []

    def test_loads_records(self, temp_data):
        records = [_make_record("2026-07-01"), _make_record("2026-07-02")]
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        storage.DATA_FILE.write_text(
            json.dumps({"version": 1, "records": records}, ensure_ascii=False),
            encoding="utf-8")
        loaded = storage.load_all()
        assert len(loaded) == 2

    def test_bak_not_created_on_read(self, temp_data):
        """load_all 不再在读操作时创建备份（仅写入时创建）"""
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        storage.DATA_FILE.write_text(
            json.dumps({"version": 1, "records": [_make_record("2026-07-01")]}, ensure_ascii=False),
            encoding="utf-8")
        storage.load_all()
        bak = storage.DATA_FILE.with_suffix(".json.bak")
        assert not bak.exists()

    def test_restore_from_bak_when_json_corrupted(self, temp_data):
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        # 备份：有效的 JSON
        bak = storage.DATA_FILE.with_suffix(".json.bak")
        records = [_make_record("2026-07-01", duration_hours=3.0)]
        bak.write_text(
            json.dumps({"version": 1, "records": records}, ensure_ascii=False),
            encoding="utf-8")
        # 原文件：损坏
        storage.DATA_FILE.write_text("{corrupted}", encoding="utf-8")
        loaded = storage.load_all()
        assert len(loaded) == 1
        assert loaded[0]["duration_hours"] == 3.0
        # 验证原文件已被备份覆盖
        assert storage.DATA_FILE.exists()
        assert json.loads(storage.DATA_FILE.read_text(encoding="utf-8"))["version"] == 1

    def test_returns_empty_when_both_corrupted(self, temp_data):
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        storage.DATA_FILE.write_text("garbage", encoding="utf-8")
        bak = storage.DATA_FILE.with_suffix(".json.bak")
        bak.write_text("also garbage", encoding="utf-8")
        with pytest.raises(storage.StorageCorruptionError):
            storage.load_all()

    def test_invalid_backup_version_does_not_replace_corrupted_main(self, temp_data):
        """版本异常的备份不能覆盖主文件或让加载异常外溢。"""
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        corrupted_main = "{corrupted}"
        storage.DATA_FILE.write_text(corrupted_main, encoding="utf-8")
        backup = storage.DATA_FILE.with_suffix(".json.bak")
        backup.write_text(
            json.dumps({"version": "invalid", "records": []}),
            encoding="utf-8",
        )

        with pytest.raises(storage.StorageCorruptionError):
            storage.load_all()
        assert storage.DATA_FILE.read_text(encoding="utf-8") == corrupted_main

    def test_add_record_preserves_unreadable_primary_and_backup(self, temp_data):
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        primary_text = "{broken primary"
        backup_text = "{broken backup"
        storage.DATA_FILE.write_text(primary_text, encoding="utf-8")
        backup = storage.DATA_FILE.with_suffix(".json.bak")
        backup.write_text(backup_text, encoding="utf-8")

        with pytest.raises(storage.StorageCorruptionError):
            storage.add_record({"type": "rest", "rest_reason": "new record"})

        assert storage.DATA_FILE.read_text(encoding="utf-8") == primary_text
        assert backup.read_text(encoding="utf-8") == backup_text


# ── add_record ──────────────────────────────────────────

class TestAddRecord:
    def test_adds_to_front(self, temp_data):
        storage.add_record(_make_record("2026-07-02", content="old"))
        storage.add_record(_make_record("2026-07-03", content="new"))
        loaded = storage.load_all()
        assert loaded[0]["content"] == "new"
        assert loaded[1]["content"] == "old"

    def test_auto_fills_timestamps(self, temp_data):
        """add_record 自动补全 date/weekday/created_at"""
        r = _make_record("ignored")
        del r["date"]
        del r["weekday"]
        del r["created_at"]
        storage.add_record(r)
        loaded = storage.load_all()
        assert loaded[0]["date"] == datetime.datetime.now().strftime("%Y-%m-%d")
        assert "created_at" in loaded[0]
        assert len(loaded[0]["date"]) == 10

    def test_concurrent_adds_merge_against_the_latest_locked_snapshot(
        self, temp_data, monkeypatch
    ):
        """两个同时开始的追加不能因共享旧快照而互相覆盖。"""
        monkeypatch.setattr(storage, "_auto_update_summary", lambda: None)
        monkeypatch.setattr(storage, "sync_daily_log", lambda records: True)

        barrier = threading.Barrier(2)
        original_acquire = storage._acquire_write_lock

        def synchronized_acquire():
            barrier.wait(timeout=5)
            return original_acquire()

        monkeypatch.setattr(storage, "_acquire_write_lock", synchronized_acquire)
        errors: list[BaseException] = []

        def add_rest(reason: str) -> None:
            try:
                storage.add_record({"type": "rest", "rest_reason": reason})
            except BaseException as error:  # pragma: no cover - assertion below reports it
                errors.append(error)

        first = threading.Thread(target=add_rest, args=("first",))
        second = threading.Thread(target=add_rest, args=("second",))
        first.start()
        second.start()
        first.join(timeout=10)
        second.join(timeout=10)

        assert not first.is_alive()
        assert not second.is_alive()
        assert errors == []
        assert {record["rest_reason"] for record in storage.load_all()} == {
            "first",
            "second",
        }


# ── marker 文件 ─────────────────────────────────────────

class TestMarker:
    def test_write_and_clear(self, temp_data):
        storage.write_marker()
        assert storage.MARKER_FILE.exists()
        marker = json.loads(storage.MARKER_FILE.read_text(encoding="utf-8"))
        assert marker["state"] == "pending"
        assert marker["source"] == "python_app"

        storage.clear_marker()
        assert not storage.MARKER_FILE.exists()

    def test_clear_no_file(self, temp_data):
        """clear_marker 在文件不存在时不应报错"""
        storage.clear_marker()  # should not raise


# ── save_all ──────────────────────────────────────────

class TestSaveAll:
    def test_save_all_creates_backup(self, temp_data):
        """save_all 直接调用后应生成 .bak"""
        storage.save_all([_make_record("2026-07-03", content="direct save")])
        bak = storage.DATA_FILE.with_suffix(".json.bak")
        assert bak.exists()
        loaded = json.loads(bak.read_text(encoding="utf-8"))
        assert loaded["version"] == 1
        assert loaded["records"][0]["content"] == "direct save"

    def test_save_all_refreshes_daily_log(self, temp_data):
        """每日学习日志是主记录的派生文件，保存后必须同步刷新。"""
        older = _make_record(
            "2026-07-19",
            weekday="周日",
            content="older record",
            duration_hours=1.0,
        )
        latest = _make_record(
            "2026-07-20",
            weekday="周一",
            content="latest record",
            duration_hours=2.5,
            blocks=[2, 4],
            category="编码 | 项目",
            stuck_point="等待子进程回收",
            next_start="补充 SIGCHLD 处理",
            notes="已验证",
        )

        # 传入乱序列表，导出的日志仍应把最新记录放在顶部。
        storage.save_all([older, latest])

        daily_log = temp_data / "logs" / "每日学习日志.md"
        assert daily_log.exists()
        content = daily_log.read_text(encoding="utf-8")
        assert "## 2026-07-20（周一）" in content
        assert "**今日总学习时长：** 2.5h" in content
        assert "**完成的学习块：** 块② 09:00-10:30 ☑ / 块④ 14:10-15:40 ☑" in content
        assert "**主要学习内容：** latest record" in content
        assert "**本次结果：**" in content
        assert "学习状态" not in content
        assert content.index("## 2026-07-20（周一）") < content.index("## 2026-07-19（周日）")

    def test_save_all_preserves_preexisting_legacy_daily_log(self, temp_data):
        """首次接管旧日志时，先保存不可从主记录恢复的历史内容。"""
        daily_log = temp_data / "logs" / "每日学习日志.md"
        daily_log.parent.mkdir(parents=True, exist_ok=True)
        legacy_content = "# 每日学习日志\n\n## 2026-06-19（周五）\n\n- legacy entry\n"
        daily_log.write_text(legacy_content, encoding="utf-8")

        storage.save_all([_make_record("2026-07-20", content="generated record")])

        legacy_backup = temp_data / "logs" / "每日学习日志.legacy.md"
        assert legacy_backup.read_text(encoding="utf-8") == legacy_content
        assert "generated record" in daily_log.read_text(encoding="utf-8")

        storage.save_all([_make_record("2026-07-21", content="next generated record")])
        assert legacy_backup.read_text(encoding="utf-8") == legacy_content

    def test_save_all_overwrites_existing(self, temp_data):
        """save_all 应覆盖而非追加"""
        storage.save_all([_make_record("2026-07-03", content="first")])
        storage.save_all([_make_record("2026-07-04", content="second")])
        loaded = storage.load_all()
        assert len(loaded) == 1
        assert loaded[0]["content"] == "second"

    def test_save_all_calls_auto_update_summary(self, temp_data):
        """save_all 后 summary.json 应自动刷新（通过 build_summary 间接验证）"""
        # 清除可能的旧 summary 文件
        from study_trace.analyze import SUMMARY_FILE
        if SUMMARY_FILE.exists():
            SUMMARY_FILE.unlink()
        storage.save_all([_make_record("2026-07-03")])
        from pathlib import Path
        # 注意：SUMMARY_FILE 指向真实目录，但 temp_data 重定向了 DATA_FILE
        # 这里只验证 save_all 能正常完成，不报错
        loaded = storage.load_all()
        assert len(loaded) == 1


# ── 辅助查询 ───────────────────────────────────────────

class TestQueries:
    def test_get_latest_empty(self, temp_data):
        assert storage.get_latest() is None

    def test_get_latest(self, temp_data):
        storage.add_record(_make_record("2026-07-03", content="latest"))
        assert storage.get_latest()["content"] == "latest"

    def test_count_records(self, temp_data):
        assert storage.count_records() == 0
        storage.add_record(_make_record("2026-07-03"))
        assert storage.count_records() == 1

    def test_get_records_since(self, temp_data):
        storage.add_record(_make_record((datetime.date.today() - datetime.timedelta(days=1)).isoformat(), content="in range"))
        result = storage.get_records_since(days=7)
        assert len(result) == 1

    def test_get_records_since_no_match(self, temp_data):
        """没有匹配时返回空列表（add_record 会覆盖日期，需用 save_all）"""
        old_date = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        storage.save_all([_make_record(old_date, content="too old")])
        result = storage.get_records_since(days=7)
        assert result == []


def test_legacy_field_migration_is_backed_up_and_idempotent(temp_data):
    legacy = _make_record(
        "2026-07-01",
        status="流畅",
        status_done="历史记录收尾",
        status_green="历史验证证据",
        status_blocked="等待复现",
        status_next="phase2-t0-01-cp02",
        must_status="partial",
    )
    storage.save_all([legacy])

    result = storage.migrate_legacy_fields()
    migrated = storage.load_all()[0]
    assert result["changed"] is True
    assert Path(result["backup"]).is_file()
    assert migrated["outcome"] == "partial"
    assert migrated["outcome_summary"] == "历史记录收尾"
    assert migrated["evidence"] == ["历史验证证据"]
    assert migrated["blocker"] == "等待复现"
    assert migrated["next_checkpoint"] == "phase2-t0-01-cp02"
    assert migrated["authority"] == "legacy_unverified"
    assert not any(key.startswith("status") for key in migrated)
    assert "must_status" not in migrated
    after_first = storage.DATA_FILE.read_bytes()
    assert storage.migrate_legacy_fields()["changed"] is False
    assert storage.DATA_FILE.read_bytes() == after_first


def test_record_authority_is_fail_closed_without_mutating_the_record():
    legacy = {"outcome": "done"}

    assert storage.record_authority(legacy) == "legacy_unverified"
    assert legacy == {"outcome": "done"}
    assert storage.record_authority({"authority": "confirmed_closeout_v1"}) == "confirmed_closeout_v1"


def test_migration_marks_plain_legacy_records_without_fabricating_checkpoints(temp_data):
    legacy = _make_record(
        "2026-07-01",
        outcome="done",
        completed_checkpoints=["phase2-t0-01-cp01"],
    )
    storage.save_all([legacy])

    storage.migrate_legacy_fields()
    migrated = storage.load_all()[0]

    assert migrated["authority"] == "legacy_unverified"
    assert migrated["completed_checkpoints"] == ["phase2-t0-01-cp01"]
    assert "checkpoint_results" not in migrated


# ── _auto_update_summary ──────────────────────────────

class TestAutoUpdateSummary:
    def test_save_triggers_build_summary(self, temp_data):
        """save_all 应触发 build_summary"""
        with patch("study_trace.analyze.build_summary") as mock_build:
            storage.save_all([_make_record("2026-07-03")])
            mock_build.assert_called_once()

    def test_writes_error_log_on_failure(self, temp_data):
        """build_summary 失败时应写入 summary-error.log"""
        with patch("study_trace.analyze.build_summary", side_effect=RuntimeError("mock failure")):
            storage.save_all([_make_record("2026-07-03")])
            err_file = storage.ERROR_LOG_FILE
            assert err_file.exists()
            content = err_file.read_text(encoding="utf-8")
            assert "mock failure" in content
