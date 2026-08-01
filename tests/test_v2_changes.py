"""TEMP_PROBLEMS.md 中已接受改进项的回归测试。"""

import csv
import datetime
import io
import json
from pathlib import Path

import pytest

from study_trace import analyze, storage
from study_trace.__main__ import _cmd_log, _write_csv, _write_report, main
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
        "outcome": "partial",
        "mastery": 3,
        "sleep_hours": 8.0,
        "rest_reason": "",
        "notes": "",
    }
    record.update(overrides)
    return record


class TestValidateRecord:
    def test_valid_record_is_accepted(self):
        assert validate_record(_make_record()) == []

    @pytest.mark.parametrize(
        ("changes", "field"),
        [
            ({"type": "sleep"}, "type"),
            ({"date": "2026/07/20"}, "date"),
            ({"outcome": "unknown"}, "outcome"),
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
            save_all([_make_record(outcome="unknown", blocks=[0])])
        assert load_all() == []

    def test_rest_record_only_requires_common_fields(self):
        assert validate_record({"type": "rest", "date": "2026-07-20", "rest_reason": "休息"}) == []


class TestCliLogExtension:
    def test_cli_log_writes_extended_fields(self, monkeypatch):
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
            "--outcome", "done",
            "--variance-reason", "低估了调试时间",
            "--task-mode", "挑战",
            "--support-level", "独立",
            "--outcome-summary", "完成测试",
            "--evidence", "C:/work/evidence/pytest.txt",
            "--blocker", "无",
            "--next-checkpoint", "继续验证",
        ])

        record = load_all()[0]
        assert record["duration_source"] == "manual"
        assert record["blocks"] == [1, 3]
        assert record["sleep_hours"] == 8.0
        assert record["mastery"] == 4
        assert record["material_type"] == ["教材/文档", "项目实战"]
        assert record["action_type"] == ["阅读", "调试/排查"]
        assert record["task_mode"] == "挑战"
        assert record["support_level"] == "独立"
        assert record["outcome"] == "done"
        assert record["outcome_summary"] == "完成测试"
        assert record["evidence"] == ["C:/work/evidence/pytest.txt"]
        assert record["blocker"] == "无"
        assert record["next_checkpoint"] == "继续验证"

    def test_cli_log_keeps_saved_record_when_marker_write_fails(self, monkeypatch):
        def fail_marker():
            raise RuntimeError("marker")

        monkeypatch.setattr(storage, "write_marker", fail_marker)

        _cmd_log(["--content", "marker failure", "--hours", "1"])

        assert load_all()[0]["content"] == "marker failure"

    @pytest.mark.parametrize("argv", [["--blocks", "0"], ["--blocks", "1", "1"]])
    def test_cli_log_rejects_invalid_blocks(self, argv):
        with pytest.raises(SystemExit):
            _cmd_log(argv)
        assert load_all() == []


class TestTopLevelCli:
    def test_direct_overview_and_analyze_route(self, monkeypatch, capsys):
        from study_trace.application import analysis as service

        monkeypatch.setattr(service, "overview", lambda days=None: {"ok": True})
        main(["overview"])
        assert json.loads(capsys.readouterr().out) == {"ok": True}

        main(["analyze", "overview"])
        assert json.loads(capsys.readouterr().out) == {"ok": True}

    def test_direct_plan_export_route(self, monkeypatch, capsys):
        from study_trace import plan_progress

        monkeypatch.setattr(plan_progress, "export_plan_markdown", lambda: "# plan export")
        main(["plan-export"])
        assert "# plan export" in capsys.readouterr().out

    def test_direct_report_route_uses_runtime_log_dir(self, monkeypatch, tmp_path, capsys):
        import study_trace.__main__ as cli
        from study_trace.application import analysis as service

        monkeypatch.setattr(service, "report_text", lambda: "# report")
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
        save_all([_make_record(outcome_summary="导出覆盖")])
        output = tmp_path / "records.csv"
        main(["export", "--format", "csv", "--output", str(output)])
        assert "已导出" in capsys.readouterr().out
        rows = list(csv.DictReader(io.StringIO(output.read_text(encoding="utf-8-sig"))))
        assert rows[0]["outcome_summary"] == "导出覆盖"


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
                outcome_summary="完成导出",
                future_field="kept",
            )
        ])
        row = next(csv.DictReader(io.StringIO(csv_text)))
        assert row["blocks"] == "1;2"
        assert row["material_type"] == "教材/文档;项目实战"
        assert row["action_type"] == "阅读;调试/排查"
        assert row["task_mode"] == "挑战"
        assert row["support_level"] == "独立"
        assert row["outcome_summary"] == "完成导出"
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
