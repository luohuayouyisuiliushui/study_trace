"""Project confirmed checkpoint throughput without inferring completion."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable


CONFIRMED_AUTHORITY = "confirmed_closeout_v1"
CHECKPOINT_RESULTS = ("done", "partial", "deferred", "blocked")
DEFAULT_WEEKLY_TARGET = {
    "minimum_done": 10,
    "maximum_done": 12,
    "count_only_confirmed_done": True,
    "reviews_count_toward_target": False,
}


def _target(policy: dict) -> tuple[int, int]:
    if not isinstance(policy, dict):
        raise ValueError("weekly policy 必须是对象")
    minimum = policy.get("minimum_done")
    maximum = policy.get("maximum_done")
    if (
        isinstance(minimum, bool)
        or isinstance(maximum, bool)
        or not isinstance(minimum, int)
        or not isinstance(maximum, int)
        or minimum < 0
        or maximum < minimum
        or policy.get("count_only_confirmed_done") is not True
        or policy.get("reviews_count_toward_target") is not False
    ):
        raise ValueError("weekly policy 与确认检查点合同不一致")
    return minimum, maximum


def _date(value: object) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _checkpoint_result(record: dict) -> tuple[str, str] | None:
    results = record.get("checkpoint_results")
    if not isinstance(results, dict):
        return None
    checkpoint_id = str(record.get("checkpoint_id") or "")
    if not checkpoint_id and len(results) == 1:
        checkpoint_id = str(next(iter(results)))
    result = results.get(checkpoint_id)
    if not checkpoint_id or result not in CHECKPOINT_RESULTS:
        return None
    return checkpoint_id, str(result)


def weekly_checkpoint_progress(
    records: Iterable[dict],
    today: dt.date | str,
    policy: dict,
) -> dict:
    """Count unique, confirmed checkpoint results in the trailing seven days."""
    minimum, maximum = _target(policy)
    target_date = _date(today)
    if target_date is None:
        raise ValueError("today 必须是 ISO 日期")
    start_date = target_date - dt.timedelta(days=6)
    counts = {result: 0 for result in CHECKPOINT_RESULTS}
    seen_sessions: set[str] = set()
    seen_checkpoints: set[tuple[str, str]] = set()
    confirmed_records = 0
    ignored_legacy = 0

    from study_trace.audit_events import effective_records

    for record in effective_records(records):
        if record.get("completion_revoked"):
            continue
        if not isinstance(record, dict) or record.get("type", "study") != "study":
            continue
        record_date = _date(record.get("date"))
        if record_date is None or not start_date <= record_date <= target_date:
            continue
        if record.get("authority") != CONFIRMED_AUTHORITY:
            ignored_legacy += 1
            continue
        session_id = str(record.get("session_id") or "")
        if session_id and session_id in seen_sessions:
            continue
        checkpoint = _checkpoint_result(record)
        if checkpoint is None:
            continue
        checkpoint_id, result = checkpoint
        checkpoint_key = (str(record.get("task_id") or ""), checkpoint_id)
        if checkpoint_key in seen_checkpoints:
            continue
        if session_id:
            seen_sessions.add(session_id)
        seen_checkpoints.add(checkpoint_key)
        counts[result] += 1
        confirmed_records += 1

    done = counts["done"]
    status = (
        "below_target"
        if done < minimum
        else "above_target"
        if done > maximum
        else "on_target"
    )
    return {
        "period_start": start_date.isoformat(),
        "period_end": target_date.isoformat(),
        "done": done,
        "minimum_done": minimum,
        "maximum_done": maximum,
        "target_status": status,
        "target_met": status == "on_target",
        "remaining_to_minimum": max(0, minimum - done),
        "remaining_to_maximum": max(0, maximum - done),
        "counts": counts,
        "confirmed_records": confirmed_records,
        "ignored_legacy": ignored_legacy,
    }
