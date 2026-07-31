"""Validation and migration guards for authenticated maintenance actions."""

from __future__ import annotations

import json

from study_trace import session_timer, storage


def validate() -> dict:
    records = storage.load_all()
    issues = [
        issue
        for index, record in enumerate(records)
        for issue in storage.validate_record(record, index)
    ]
    return {"ok": not issues, "records": len(records), "issues": issues}


def migration_preflight() -> dict:
    timer = session_timer.status()
    drafts = storage.get_data_dir() / "checkin-drafts"
    undiscarded: list[str] = []
    if drafts.exists():
        for item in sorted(drafts.glob("*.json")):
            if not item.is_file():
                continue
            try:
                draft = json.loads(item.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                undiscarded.append(item.name)
                continue
            if not isinstance(draft, dict) or not draft.get("saved_record_id"):
                undiscarded.append(item.name)
    blockers = []
    if timer.get("state") in {"running", "paused"}:
        blockers.append("计时器必须处于非活动状态")
    if undiscarded:
        blockers.append("存在未丢弃的 closeout 草稿")
    return {"ok": not blockers, "timer_state": timer.get("state"), "undiscarded_drafts": undiscarded, "blockers": blockers}


def migrate_legacy(confirmation: str) -> dict:
    if confirmation != "MIGRATE":
        raise ValueError("迁移需要输入 MIGRATE 确认")
    preflight = migration_preflight()
    if not preflight["ok"]:
        raise RuntimeError("；".join(preflight["blockers"]))
    return storage.migrate_legacy_fields()
