from __future__ import annotations

import json
from pathlib import Path


def test_cli_help_uses_unified_actions_and_adaptive_review_contract():
    from study_trace import __main__ as cli

    assert "首个未闭环动作" in cli.HELP
    assert "1/3/7/14/30" in cli.HELP
    assert "1/7/30" not in cli.HELP
    assert "验证当前动作证据" in cli.HELP


def test_analysis_cli_delegates_read_models_to_application_services(
    monkeypatch, capsys
):
    from study_trace import __main__ as cli
    from study_trace.application import analysis as service

    calls = []
    monkeypatch.setattr(
        service,
        "overview",
        lambda days=None: calls.append(("overview", days)) or {"view": "overview"},
    )
    monkeypatch.setattr(
        service,
        "weekly",
        lambda: calls.append(("weekly", None)) or {"view": "weekly"},
    )

    cli.main(["overview", "--days", "7"])
    assert json.loads(capsys.readouterr().out) == {"view": "overview"}
    cli.main(["weekly"])
    assert json.loads(capsys.readouterr().out) == {"view": "weekly"}
    assert calls == [("overview", 7), ("weekly", None)]


def test_log_cli_delegates_persistence_to_record_service(monkeypatch, capsys):
    from study_trace import __main__ as cli
    from study_trace import storage
    from study_trace.application import records as service

    saved = []
    monkeypatch.setattr(storage, "load_all", lambda: [])
    monkeypatch.setattr(storage, "write_marker", lambda: None)
    monkeypatch.setattr(
        service,
        "create_ordinary_record",
        lambda values, **kwargs: saved.append((values, kwargs)) or values,
    )

    cli.main(["log", "--content", "shared service", "--hours", "1"])

    assert saved[0][0]["content"] == "shared service"
    assert saved[0][0]["duration_hours"] == 1.0
    assert "已记录" in capsys.readouterr().out


def test_interactive_checkin_delegates_confirmed_save(monkeypatch, capsys):
    from study_trace import __main__ as cli
    from study_trace.application import records as service

    saved = []
    responses = iter(
        ["学习", "今天", "共享用例层", "1", "无", "无", "确认保存"]
    )
    monkeypatch.setattr(cli, "_get_today_assistant_hours", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(responses))
    monkeypatch.setattr(
        service,
        "create_checkin",
        lambda answers, **kwargs: saved.append((answers, kwargs)) or answers,
    )

    cli.main(["checkin"])

    assert saved[0][0]["content"] == "共享用例层"
    assert saved[0][1] == {"confirmed": True, "assistant_hours": None}
    assert "已保存对话式记录" in capsys.readouterr().out


def test_validate_and_migrate_cli_delegate_to_maintenance_service(
    monkeypatch, capsys
):
    from study_trace import __main__ as cli
    from study_trace.application import maintenance as service

    calls = []
    monkeypatch.setattr(
        service,
        "validate",
        lambda: calls.append("validate")
        or {"ok": True, "records": 2, "issues": []},
    )
    monkeypatch.setattr(
        service,
        "migrate_legacy",
        lambda confirmation: calls.append(("migrate", confirmation))
        or {"migrated": 0},
    )

    cli.main(["validate"])
    assert "共计 2 条记录" in capsys.readouterr().out
    cli.main(["migrate-legacy"])
    assert json.loads(capsys.readouterr().out) == {"migrated": 0}
    assert calls == ["validate", ("migrate", "MIGRATE")]


def test_daily_plan_and_timer_cli_delegate_to_application_services(
    monkeypatch, capsys
):
    from study_trace import __main__ as cli
    from study_trace.application import daily, timer

    plan_calls = []
    timer_calls = []
    monkeypatch.setattr(
        daily,
        "get_daily_plan",
        lambda **kwargs: plan_calls.append(kwargs)
        or {"state": "empty", "message": "none", "cards": []},
    )
    monkeypatch.setattr(
        timer,
        "get_timer_status",
        lambda: timer_calls.append("status")
        or {"state": "idle", "elapsed_seconds": 0},
    )

    cli.main(["daily-plan", "--format", "json", "--readiness", "low"])
    assert json.loads(capsys.readouterr().out)["state"] == "empty"
    cli.main(["timer", "status", "--json"])
    assert json.loads(capsys.readouterr().out)["state"] == "idle"
    assert plan_calls[0]["readiness"] == "low"
    assert timer_calls == ["status"]


def test_review_list_cli_delegates_to_record_service(monkeypatch, capsys):
    from study_trace import __main__ as cli
    from study_trace.application import records as service

    calls = []
    monkeypatch.setattr(
        service,
        "due_reviews",
        lambda **kwargs: calls.append(kwargs)
        or [{"kind": "review", "checkpoint_id": "cp01", "interval_days": 7}],
    )

    cli.main(["review", "list", "--json"])

    assert json.loads(capsys.readouterr().out)[0]["checkpoint_id"] == "cp01"
    assert calls == [{"catalog_path": None}]


def test_review_list_cli_formats_adaptive_dimension_without_checkpoint(
    monkeypatch,
    capsys,
):
    from study_trace import __main__ as cli
    from study_trace.application import records as service

    monkeypatch.setattr(
        service,
        "due_reviews",
        lambda **_kwargs: [
            {
                "kind": "review",
                "task_id": "phase2-t0-01",
                "dimension": "theory",
                "stage": 1,
                "interval_days": 3,
                "due_date": "2026-08-05",
            }
        ],
    )

    cli.main(["review", "list"])

    output = capsys.readouterr().out
    assert "phase2-t0-01 / theory" in output
    assert "第 3 天" in output


def test_verify_cli_delegates_to_closeout_service(monkeypatch, capsys):
    from study_trace import __main__ as cli
    from study_trace.application import closeout as service

    calls = []
    monkeypatch.setattr(
        service,
        "verify_selected_checkpoint",
        lambda **kwargs: calls.append(kwargs)
        or {"status": "pass", "errors": []},
        raising=False,
    )

    cli.main(["verify", "--format", "json", "--task", "task-1"])

    assert json.loads(capsys.readouterr().out)["status"] == "pass"
    assert calls[0]["task_override"] == "task-1"


def test_closeout_cli_prepare_and_save_delegate_to_closeout_service(
    monkeypatch, capsys, tmp_path
):
    from study_trace import __main__ as cli
    from study_trace.application import closeout as service

    calls = []
    draft_path = tmp_path / "draft.json"
    monkeypatch.setattr(
        service,
        "prepare_cli_closeout",
        lambda **kwargs: calls.append(("prepare", kwargs))
        or {"draft": {"draft_id": "draft-1"}, "draft_path": draft_path},
        raising=False,
    )
    monkeypatch.setattr(
        service,
        "confirm_cli_closeout",
        lambda path, updates, **kwargs: calls.append(
            ("save", Path(path), updates, kwargs)
        )
        or {"saved_record_id": "record-1"},
        raising=False,
    )

    cli.main(["closeout", "prepare", "--no-ai", "--task", "task-1"])
    prepared = json.loads(capsys.readouterr().out)
    assert prepared["draft_path"] == str(draft_path)

    cli.main(
        [
            "closeout",
            "save",
            "--draft",
            str(draft_path),
            "--confirm",
            "--summary",
            "confirmed",
        ]
    )
    assert json.loads(capsys.readouterr().out)["saved_record_id"] == "record-1"
    assert calls[0][0] == "prepare"
    assert calls[1][0] == "save"
    assert calls[1][2]["outcome_summary"] == "confirmed"
