"""Validation and migration guards for authenticated maintenance actions."""

from __future__ import annotations

from study_trace import session_timer, storage


def validate() -> dict:
    records = storage.load_all()
    issues = [issue for index, record in enumerate(records) for issue in storage.validate_record(record, index)]
    return {"ok": not issues, "records": len(records), "issues": issues}


def migration_preflight() -> dict:
    timer = session_timer.status()
    drafts = storage.get_data_dir() / "checkin-drafts"
    undiscarded = [item.name for item in drafts.glob("*.json") if item.is_file() and "saved_record_id" not in item.read_text(encoding="utf-8", errors="replace") ] if drafts.exists() else []
    blockers = []
    if timer.get("state") != "idle": blockers.append("计时器必须处于 idle")
    if undiscarded: blockers.append("存在未丢弃的 closeout 草稿")
    return {"ok": not blockers, "timer_state": timer.get("state"), "undiscarded_drafts": undiscarded, "blockers": blockers}


def migrate_legacy(confirmation: str) -> dict:
    if confirmation != "MIGRATE": raise ValueError("迁移需要输入 MIGRATE 确认")
    preflight = migration_preflight()
    if not preflight["ok"]: raise RuntimeError("；".join(preflight["blockers"]))
    return storage.migrate_legacy_fields()
