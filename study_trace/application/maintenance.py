"""Validation and migration guards for authenticated maintenance actions."""

from __future__ import annotations

from collections import Counter
import json

from study_trace import session_timer, storage


def validate() -> dict:
    records = storage.load_all()
    issues: list[str] = []
    dates: Counter[str] = Counter()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            issues.extend(storage.validate_record(record, index))
            continue
        date = str(record.get("date", "?"))
        dates[date] += 1
        issues.extend(storage.validate_record(record, index))
        duration = record.get("duration_hours")
        if (
            record.get("type") == "study"
            and not str(record.get("content", "")).strip()
            and not duration
            and not record.get("blocks")
        ):
            issues.append(f"[{index}] {date}: 空学习记录（无内容/时长/学习块）")
        if (
            isinstance(duration, (int, float))
            and not isinstance(duration, bool)
            and duration > 12
        ):
            issues.append(f"[{index}] {date}: 时长 {duration}h 异常（超过 12h）")
        if "record_id" not in record:
            issues.append(f"[{index}] {date}: 缺少 record_id（旧记录，不影响功能）")
    for date, count in dates.items():
        if count > 1:
            issues.append(f"{date}: 同日 {count} 条记录（可能有重复）")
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
