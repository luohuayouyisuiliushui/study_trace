"""TEMP_PROBLEMS.md 中已接受改进项的回归测试。"""

import csv
import datetime
import io
import json
from pathlib import Path

import pytest

from study_trace import analyze, storage
from study_trace.__main__ import _cmd_log, _write_csv, _write_report, main
from study_trace.gui import expected_block_hours, has_block_hour_mismatch
from study_trace.storage import BLOCK_NAMES, MAX_BLOCK, load_all, save_all, validate_record


def _make_record(**overrides) -> dict:
    record = {
        "type": "study",
        "date": "2026-07-20",
        "duration_hours": 2.0,
        "blocks": [2, 3],
        "content": "test",
        "category": "编码",
        "stuck_point": "无",
        "status": "流畅",
        "mastery": 3,
        "sleep_hours": 8.0,
        "rest_reason": "",
        "notes": "",
    }
    record.update(overrides)
    return record


class TestValidateRecord:
    def test_valid_record_and_legacy_status_are_accepted(self):
        assert validate_record(_make_record()) == []
        assert validate_record(_make_record(status="未记录")) == []

    @pytest.mark.parametrize(
        ("changes", "field"),
        [
            ({"type": "sleep"}, "type"),
            ({"date": "2026/07/20"}, "date"),
            ({"status": "超级流畅"}, "status"),
            ({"duration_hours": float("nan")}, "duration_hours"),
            ({"blocks": [1, 1]}, "blocks"),
            ({"mastery": True}, "mastery"),
            ({"material_type": ["不存在" ]}, "material_type"),
        ],
    )
    def test_invalid_schema_values_are_reported(self, changes, field):
        issues = validate_record(_make_record(**changes))
        assert any(field in issue for issue in issues)

    def test_save_all_rejects_invalid_record(self):
        with pytest.raises(ValueError, match="记录数据校验失败"):
            save_all([_make_record(status="无效状态", blocks=[0])])
        assert load_all() == []

    def test_rest_record_only_requires_common_fields(self):
        assert validate_record({"type": "rest", "date": "2026-07-20", "rest_reason": "休息"}) == []


class TestCliLogExtension:
    def test_cli_log_writes_extended_fields(self, monkeypatch):
        monkeypatch.setattr(storage, "_sync_status_md", lambda record: None)
        _cmd_log([
            "--content", "CLI 全字段测试",
            "--hours", "2.5",
            "--blocks", "1", "3",
            "--sleep", "8",
            "--mastery", "4",
            "--material", "教材/文档,项目实战",
            "--action", "阅读,调试/排查",
            "--estimate", "120",
            "--v7-task-ref", "phase1-week1",
            "--must-status", "done",
            "--variance-reason", "低估了调试时间",
            "--task-mode", "挑战",
            "--support-level", "独立",
            "--status-done", "完成测试",
            "--status-green", "pytest 通过",
            "--status-blocked", "无",
            "--status-next", "继续验证",
            "--status-must", "保留记录",
            "--status-should", "补充测试",
            "--status-could", "整理笔记",
        ])

        record = load_all()[0]
        assert record["blocks"] == [1, 3]
        assert record["sleep_hours"] == 8.0
        assert record["mastery"] == 4
        assert record["material_type"] == ["教材/文档", "项目实战"]
        assert record["action_type"] == ["阅读", "调试/排查"]
        assert record["task_mode"] == "挑战"
        assert record["support_level"] == "独立"
        assert record["status_done"] == "完成测试"
        assert record["status_green"] == "pytest 通过"
        assert record["status_blocked"] == "无"
        assert record["status_next"] == "继续验证"
        assert record["status_must"] == "保留记录"
        assert record["status_should"] == "补充测试"
        assert record["status_could"] == "整理笔记"

    def test_cli_log_keeps_saved_record_when_marker_write_fails(self, monkeypatch):
        def fail_marker():
            raise RuntimeError("marker")

        monkeypatch.setattr(storage, "_sync_status_md", lambda record: None)
        monkeypatch.setattr(storage, "write_marker", fail_marker)

        _cmd_log(["--content", "marker failure", "--hours", "1"])

        assert load_all()[0]["content"] == "marker failure"

    @pytest.mark.parametrize("argv", [["--blocks", "0"], ["--blocks", "1", "1"]])
    def test_cli_log_rejects_invalid_blocks(self, argv):
        with pytest.raises(SystemExit):
            _cmd_log(argv)
        assert load_all() == []


class TestTopLevelCli:
    def test_direct_status_and_legacy_analyze_route(self, monkeypatch, capsys):
        monkeypatch.setattr(analyze, "get_status", lambda: {"ok": True})
        main(["status"])
        assert json.loads(capsys.readouterr().out) == {"ok": True}

        main(["analyze", "status"])
        assert json.loads(capsys.readouterr().out) == {"ok": True}

    def test_direct_plan_export_route(self, monkeypatch, capsys):
        from study_trace import plan_progress

        monkeypatch.setattr(plan_progress, "export_plan_markdown", lambda: "# plan export")
        main(["plan-export"])
        assert "# plan export" in capsys.readouterr().out

    def test_direct_report_route_uses_runtime_log_dir(self, monkeypatch, tmp_path, capsys):
        import study_trace.__main__ as cli

        monkeypatch.setattr(analyze, "get_report", lambda: "# report")
        runtime_data_dir = tmp_path / "isolated-runtime" / "data"
        storage.set_data_dir(runtime_data_dir)
        project_root = tmp_path / "project-root"
        monkeypatch.setattr(cli, "PROJECT_ROOT", project_root)
        main(["report"])
        output = capsys.readouterr().out
        reports = list((runtime_data_dir.parent / "logs").glob("学习周报_*.md"))
        assert "报告已保存至" in output
        assert len(reports) == 1
        assert reports[0].read_text(encoding="utf-8") == "# report"
        assert not (project_root / "logs").exists()

    def test_direct_export_writes_csv(self, tmp_path, capsys):
        save_all([_make_record(status_done="导出覆盖")])
        output = tmp_path / "records.csv"
        main(["export", "--format", "csv", "--output", str(output)])
        assert "已导出" in capsys.readouterr().out
        rows = list(csv.DictReader(io.StringIO(output.read_text(encoding="utf-8-sig"))))
        assert rows[0]["status_done"] == "导出覆盖"


class TestBlockHourValidation:
    def test_expected_hours_and_matching_values(self):
        assert expected_block_hours([1, 2]) == 3.0
        assert not has_block_hour_mismatch([1, 2], 3.0)
        assert not has_block_hour_mismatch([1], 2.5)

    def test_mismatch_and_empty_values(self):
        assert has_block_hour_mismatch([1], 2.6)
        assert not has_block_hour_mismatch([], 4.0)
        assert not has_block_hour_mismatch([1], None)


class TestReportAndCsvExport:
    def test_report_filename_uses_timestamp_and_does_not_overwrite(self, tmp_path):
        generated_at = datetime.datetime(2026, 7, 21, 20, 30)
        first = _write_report("first", output_dir=tmp_path, generated_at=generated_at)
        second = _write_report("second", output_dir=tmp_path, generated_at=generated_at)

        assert first.name == "学习周报_20260721_2030.md"
        assert second.name == "学习周报_20260721_2030_2.md"
        assert first.read_text(encoding="utf-8") == "first"
        assert second.read_text(encoding="utf-8") == "second"

    def test_export_csv_keeps_status_lists_and_future_fields(self):
        csv_text = analyze.export_csv([
            _make_record(
                blocks=[1, 2],
                material_type=["教材/文档", "项目实战"],
                action_type=["阅读", "调试/排查"],
                task_mode="挑战",
                support_level="独立",
                status_done="完成导出",
                future_field="kept",
            )
        ])
        row = next(csv.DictReader(io.StringIO(csv_text)))
        assert row["blocks"] == "1;2"
        assert row["material_type"] == "教材/文档;项目实战"
        assert row["action_type"] == "阅读;调试/排查"
        assert row["task_mode"] == "挑战"
        assert row["support_level"] == "独立"
        assert row["status_done"] == "完成导出"
        assert row["future_field"] == "kept"

    def test_export_csv_empty_has_header_and_writer_uses_utf8_sig(self, tmp_path):
        csv_text = analyze.export_csv([])
        assert csv_text.startswith("date,")
        output = _write_csv(csv_text, str(tmp_path / "records.csv"))
        assert output.read_text(encoding="utf-8-sig") == csv_text


class TestEndToEndFilesystem:
    def test_save_load_and_backup_recovery(self):
        valid = _make_record(content="原始数据")
        save_all([valid])
        backup = storage.DATA_FILE.with_suffix(".json.bak")
        backup_text = backup.read_text(encoding="utf-8")

        storage.DATA_FILE.write_text("{corrupted json", encoding="utf-8")
        assert load_all() == [valid]
        assert backup.read_text(encoding="utf-8") == backup_text
        assert json.loads(storage.DATA_FILE.read_text(encoding="utf-8"))["records"] == [valid]

    def test_both_corrupted_files_raise_without_overwriting(self):
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        storage.DATA_FILE.write_text("{broken", encoding="utf-8")
        storage.DATA_FILE.with_suffix(".json.bak").write_text("also broken", encoding="utf-8")
        with pytest.raises(storage.StorageCorruptionError):
            load_all()

    def test_v0_document_is_upgraded_and_persisted(self):
        storage.DATA_DIR.mkdir(parents=True, exist_ok=True)
        storage.DATA_FILE.write_text(
            json.dumps({"records": [{"type": "study", "date": "2026-01-01"}]}),
            encoding="utf-8",
        )
        assert len(load_all()) == 1
        persisted = json.loads(storage.DATA_FILE.read_text(encoding="utf-8"))
        assert persisted["version"] == 1


class TestBlockDefinitions:
    def test_max_block_is_available(self):
        assert 7 in BLOCK_NAMES
        assert MAX_BLOCK >= 7
