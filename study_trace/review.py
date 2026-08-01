"""Project legacy and adaptive review work from append-only records."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

from study_trace.learning_progress import CONFIRMED_AUTHORITY


REVIEW_AUTHORITY = "confirmed_review_v1"
REVIEW_RESULTS = {"passed", "failed"}
ADAPTIVE_REVIEW_AUTHORITY = "confirmed_review_v2"
ADAPTIVE_REVIEW_RESULTS = {"passed", "failed", "partial", "deferred"}
DEFAULT_REVIEW_POLICY = {
    "interval_days": [1, 7, 30],
    "failure_action": "reinforcement",
}


def _policy(policy: dict) -> list[int]:
    if not isinstance(policy, dict) or policy.get("failure_action") != "reinforcement":
        raise ValueError("review policy 与 reinforcement 合同不一致")
    intervals = policy.get("interval_days")
    if (
        not isinstance(intervals, list)
        or not intervals
        or intervals != sorted(set(intervals))
        or any(isinstance(item, bool) or not isinstance(item, int) or item <= 0 for item in intervals)
    ):
        raise ValueError("review policy interval_days 无效")
    return intervals


def _adaptive_policy(policy: dict) -> tuple[list[str], list[int], int]:
    if not isinstance(policy, dict) or policy.get("failure_action") != "reinforcement":
        raise ValueError("adaptive review policy 与 reinforcement 合同不一致")
    dimensions = policy.get("dimensions")
    intervals = policy.get("pass_intervals_days")
    limit = policy.get("daily_priority_limit")
    if dimensions != ["theory", "practice"]:
        raise ValueError("adaptive review policy dimensions 无效")
    if (
        not isinstance(intervals, list)
        or not intervals
        or intervals != sorted(set(intervals))
        or any(
            isinstance(item, bool) or not isinstance(item, int) or item <= 0
            for item in intervals
        )
    ):
        raise ValueError("adaptive review policy pass_intervals_days 无效")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("adaptive review policy daily_priority_limit 无效")
    return list(dimensions), list(intervals), limit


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


def _effective_records(records: Iterable[dict]) -> list[dict]:
    from study_trace.audit_events import effective_records

    return effective_records(record for record in records if isinstance(record, dict))


def _confirmed_source(record: dict) -> tuple[str, str] | None:
    if (
        record.get("type", "study") != "study"
        or record.get("authority") != CONFIRMED_AUTHORITY
        or record.get("completion_revoked")
        or not str(record.get("record_id") or "").strip()
    ):
        return None
    checkpoint_id = str(record.get("checkpoint_id") or "")
    results = record.get("checkpoint_results")
    if not checkpoint_id or not isinstance(results, dict) or results.get(checkpoint_id) != "done":
        return None
    return str(record.get("record_id")), checkpoint_id


def due_reviews(
    records: Iterable[dict],
    today: dt.date | str,
    policy: dict,
) -> list[dict]:
    """Return due review or reinforcement items without mutating history."""
    if isinstance(policy, dict) and "pass_intervals_days" in policy:
        return project_review_queue(records, policy, today)
    intervals = _policy(policy)
    target_date = _date(today)
    if target_date is None:
        raise ValueError("today 必须是 ISO 日期")
    actual_records = _effective_records(records)
    completed: dict[tuple[str, int], dict] = {}
    for record in actual_records:
        if record.get("type") != "review" or record.get("authority") != REVIEW_AUTHORITY:
            continue
        source_id = str(record.get("source_record_id") or "")
        interval = record.get("interval_days")
        if source_id and isinstance(interval, int) and not isinstance(interval, bool):
            completed.setdefault((source_id, interval), record)

    queue: list[dict] = []
    for source in actual_records:
        identity = _confirmed_source(source)
        source_date = _date(source.get("date"))
        if identity is None or source_date is None:
            continue
        source_id, checkpoint_id = identity
        for interval in intervals:
            due_date = source_date + dt.timedelta(days=interval)
            if due_date > target_date:
                continue
            existing = completed.get((source_id, interval))
            base = {
                "source_record_id": source_id,
                "task_id": str(source.get("task_id") or ""),
                "checkpoint_id": checkpoint_id,
                "interval_days": interval,
                "due_date": due_date.isoformat(),
                "overdue_days": (target_date - due_date).days,
            }
            if existing is None:
                queue.append({
                    "id": f"review:{source_id}:{interval}",
                    "kind": "review",
                    **base,
                })
            elif existing.get("result") == "failed":
                queue.append({
                    "id": f"reinforcement:{source_id}:{interval}",
                    "kind": "reinforcement",
                    **base,
                    "failed_review_id": str(existing.get("record_id") or f"review:{source_id}:{interval}"),
                })
    return sorted(
        queue,
        key=lambda item: (item["due_date"], item["source_record_id"], item["interval_days"]),
    )


def _record_order(record: dict, index: int) -> tuple[dt.date, str, int]:
    return (
        _date(record.get("date")) or dt.date.min,
        str(record.get("created_at") or record.get("record_id") or ""),
        index,
    )


def _adaptive_sources(
    records: list[dict],
    current_task_revisions: dict[str, int] | None = None,
) -> list[tuple[dict, str]]:
    attempts = [
        (index, record)
        for index, record in enumerate(records)
        if record.get("type", "study") == "study"
        and record.get("record_schema") == "task-attempt-v2"
        and record.get("authority") == "confirmed_closeout_v2"
        and not record.get("completion_revoked")
        and str(record.get("record_id") or "").strip()
        and isinstance(record.get("task_revision"), int)
        and not isinstance(record.get("task_revision"), bool)
    ]
    if current_task_revisions is not None:
        attempts = [
            (index, record)
            for index, record in attempts
            if current_task_revisions.get(str(record.get("task_id") or ""))
            == record.get("task_revision")
        ]
    newest_revision: dict[str, int] = {}
    for _index, record in attempts:
        task_id = str(record.get("task_id") or "")
        newest_revision[task_id] = max(
            newest_revision.get(task_id, 0), int(record["task_revision"])
        )

    selected: dict[tuple[str, int, str], tuple[int, dict]] = {}
    for index, record in attempts:
        task_id = str(record.get("task_id") or "")
        revision = int(record["task_revision"])
        if revision != newest_revision.get(task_id):
            continue
        dimensions: list[str] = []
        if record.get("theory_result") == "passed":
            dimensions.append("theory")
        if (
            record.get("practice_result") == "passed"
            and record.get("evidence_level") == "independent"
        ):
            dimensions.append("practice")
        for dimension in dimensions:
            key = (task_id, revision, dimension)
            previous = selected.get(key)
            if previous is None or _record_order(record, index) > _record_order(
                previous[1], previous[0]
            ):
                selected[key] = (index, record)
    return [
        (record, dimension)
        for (_task_id, _revision, dimension), (_index, record) in sorted(
            selected.items(), key=lambda item: item[0]
        )
    ]


def _adaptive_events(records: list[dict], source_id: str, dimension: str) -> list[dict]:
    events = [
        (index, record)
        for index, record in enumerate(records)
        if record.get("type") == "review"
        and record.get("record_schema") == "task-review-v2"
        and record.get("authority") == ADAPTIVE_REVIEW_AUTHORITY
        and record.get("source_record_id") == source_id
        and record.get("dimension") == dimension
        and record.get("result") in ADAPTIVE_REVIEW_RESULTS
        and _date(record.get("date")) is not None
    ]
    events.sort(key=lambda item: _record_order(item[1], item[0]))
    return [record for _index, record in events]


def project_review_queue(
    records: Iterable[dict],
    policy: dict,
    today: dt.date | str,
    *,
    current_task_revisions: dict[str, int] | None = None,
) -> list[dict]:
    """Project one independent adaptive schedule per task and dimension."""
    if "pass_intervals_days" not in policy:
        return due_reviews(records, today, policy)
    dimensions, intervals, limit = _adaptive_policy(policy)
    target_date = _date(today)
    if target_date is None:
        raise ValueError("today 必须是 ISO 日期")
    actual_records = _effective_records(records)
    consumed_today = sum(
        1
        for record in actual_records
        if record.get("type") == "review"
        and record.get("authority") == ADAPTIVE_REVIEW_AUTHORITY
        and record.get("result") in ADAPTIVE_REVIEW_RESULTS
        and _date(record.get("date")) == target_date
    )
    processed_today = consumed_today >= limit

    queue: list[dict] = []
    for source, dimension in _adaptive_sources(
        actual_records, current_task_revisions
    ):
        if dimension not in dimensions:
            continue
        source_id = str(source["record_id"])
        events = _adaptive_events(actual_records, source_id, dimension)
        kind = "review"
        failed_review_id = ""
        if not events:
            stage = 0
            anchor = _date(source.get("date"))
            due_date = (
                anchor + dt.timedelta(days=intervals[stage])
                if anchor is not None
                else None
            )
        else:
            latest = events[-1]
            anchor = _date(latest.get("date"))
            if latest.get("result") == "passed":
                if latest.get("action_kind") == "reinforcement":
                    stage = 0
                else:
                    previous_stage = latest.get("stage")
                    if (
                        isinstance(previous_stage, bool)
                        or not isinstance(previous_stage, int)
                    ):
                        continue
                    stage = previous_stage + 1
                    if stage >= len(intervals):
                        continue
                due_date = (
                    anchor + dt.timedelta(days=intervals[stage])
                    if anchor is not None
                    else None
                )
            elif latest.get("result") == "failed":
                previous_stage = latest.get("stage")
                stage = (
                    previous_stage
                    if isinstance(previous_stage, int)
                    and not isinstance(previous_stage, bool)
                    and 0 <= previous_stage < len(intervals)
                    else 0
                )
                kind = "reinforcement"
                failed_review_id = str(latest.get("record_id") or "")
                due_date = anchor
            else:
                # partial/deferred：次日重排，保留原 stage 与原 action_kind；
                # 只有 review failed 才新进入 reinforcement。
                previous_stage = latest.get("stage")
                stage = (
                    previous_stage
                    if isinstance(previous_stage, int)
                    and not isinstance(previous_stage, bool)
                    and 0 <= previous_stage < len(intervals)
                    else 0
                )
                kind = (
                    str(latest.get("action_kind") or "review")
                    if latest.get("action_kind") in {"review", "reinforcement"}
                    else "review"
                )
                due_date = (
                    anchor + dt.timedelta(days=1)
                    if anchor is not None
                    else None
                )
        if anchor is None or due_date is None:
            continue
        interval = intervals[stage]
        if due_date > target_date:
            continue
        action_id = f"{kind}:{source_id}:{dimension}:s{stage}"
        item = {
            "id": action_id,
            "kind": kind,
            "action_id": action_id,
            "execution_model": "task-capability-v1",
            "source_record_id": source_id,
            "task_id": str(source.get("task_id") or ""),
            "task_revision": source.get("task_revision"),
            "dimension": dimension,
            "stage": stage,
            "interval_days": interval,
            "due_date": due_date.isoformat(),
            "overdue_days": (target_date - due_date).days,
            "processed_today": processed_today,
        }
        if failed_review_id:
            item["failed_review_id"] = failed_review_id
        queue.append(item)
    return sorted(
        queue,
        key=lambda item: (
            0 if item["kind"] == "reinforcement" else 1,
            item["due_date"],
            item["task_id"],
            item["dimension"],
        ),
    )


def build_review_record(
    source_record: dict,
    interval_days: int,
    result: str,
    evidence: list[str],
    *,
    confirmed: bool,
    existing_records: Iterable[dict],
    policy: dict = DEFAULT_REVIEW_POLICY,
    reviewed_on: dt.date | str | None = None,
    dimension: str | None = None,
    stage: int | None = None,
    action_kind: str = "review",
    current_task_revisions: dict[str, int] | None = None,
) -> dict:
    """Build a confirmed review record without writing or changing its source."""
    if isinstance(policy, dict) and "pass_intervals_days" in policy:
        return _build_adaptive_review_record(
            source_record,
            interval_days,
            result,
            evidence,
            confirmed=confirmed,
            existing_records=existing_records,
            policy=policy,
            reviewed_on=reviewed_on,
            dimension=dimension,
            stage=stage,
            action_kind=action_kind,
            current_task_revisions=current_task_revisions,
        )
    if confirmed is not True:
        raise ValueError("保存复习记录前需要明确确认")
    intervals = _policy(policy)
    if interval_days not in intervals:
        raise ValueError("interval_days 不在 review policy 中")
    identity = _confirmed_source(source_record)
    if identity is None:
        raise ValueError("复习源必须是 confirmed closeout 的 done 检查点")
    if result not in REVIEW_RESULTS:
        raise ValueError(f"review result 必须是 {sorted(REVIEW_RESULTS)}")
    if (
        not isinstance(evidence, list)
        or not evidence
        or any(not isinstance(item, str) or not item.strip() for item in evidence)
    ):
        raise ValueError("复习 evidence 必须是非空文本数组")
    source_id, checkpoint_id = identity
    if any(
        isinstance(record, dict)
        and record.get("type") == "review"
        and record.get("source_record_id") == source_id
        and record.get("interval_days") == interval_days
        for record in existing_records
    ):
        raise ValueError("该源记录和间隔的复习记录重复")

    review_date = _date(reviewed_on or dt.date.today())
    source_date = _date(source_record.get("date"))
    if review_date is None or source_date is None:
        raise ValueError("复习日期或源记录日期无效")
    due_date = source_date + dt.timedelta(days=interval_days)
    if review_date < due_date:
        raise ValueError(f"第 {interval_days} 天复习尚未到期")
    return {
        "type": "review",
        "record_id": f"review:{source_id}:{interval_days}",
        "date": review_date.isoformat(),
        "authority": REVIEW_AUTHORITY,
        "source_record_id": source_id,
        "task_id": str(source_record.get("task_id") or ""),
        "checkpoint_id": checkpoint_id,
        "interval_days": interval_days,
        "result": result,
        "evidence": [item.strip() for item in evidence],
    }


def _build_adaptive_review_record(
    source_record: dict,
    interval_days: int,
    result: str,
    evidence: list[str],
    *,
    confirmed: bool,
    existing_records: Iterable[dict],
    policy: dict,
    reviewed_on: dt.date | str | None,
    dimension: str | None,
    stage: int | None,
    action_kind: str,
    current_task_revisions: dict[str, int] | None = None,
) -> dict:
    if confirmed is not True:
        raise ValueError("保存复习记录前需要明确确认")
    dimensions, intervals, _limit = _adaptive_policy(policy)
    if dimension not in dimensions:
        raise ValueError("adaptive review dimension 无效")
    if (
        isinstance(stage, bool)
        or not isinstance(stage, int)
        or stage < 0
        or stage >= len(intervals)
        or intervals[stage] != interval_days
    ):
        raise ValueError("adaptive review stage/interval 无效")
    if action_kind not in {"review", "reinforcement"}:
        raise ValueError("adaptive review action_kind 无效")
    if result not in ADAPTIVE_REVIEW_RESULTS:
        raise ValueError(f"review result 必须是 {sorted(ADAPTIVE_REVIEW_RESULTS)}")
    if (
        not isinstance(evidence, list)
        or not evidence
        or any(not isinstance(item, str) or not item.strip() for item in evidence)
    ):
        raise ValueError("复习 evidence 必须是非空文本数组")
    if (
        source_record.get("record_schema") != "task-attempt-v2"
        or source_record.get("authority") != "confirmed_closeout_v2"
        or not str(source_record.get("record_id") or "").strip()
        or (dimension == "theory" and source_record.get("theory_result") != "passed")
        or (
            dimension == "practice"
            and (
                source_record.get("practice_result") != "passed"
                or source_record.get("evidence_level") != "independent"
            )
        )
    ):
        raise ValueError("adaptive review 源记录没有对应维度的独立通过事实")
    review_date = _date(reviewed_on or dt.date.today())
    if review_date is None:
        raise ValueError("复习日期无效")
    source_id = str(source_record["record_id"])
    action_id = f"{action_kind}:{source_id}:{dimension}:s{stage}"
    records = [record for record in existing_records if isinstance(record, dict)]
    queue = project_review_queue(
        [*records, source_record], policy, review_date,
        current_task_revisions=current_task_revisions,
    )
    head = queue[0] if queue else None
    if head is None:
        raise ValueError("复习动作尚未到期")
    if head.get("processed_today"):
        raise ValueError("今天的复习优先额度已经使用")
    if head["id"] != action_id:
        raise ValueError("只能保存队列首个未处理复习动作")
    if any(
        record.get("type") == "review"
        and record.get("authority") == ADAPTIVE_REVIEW_AUTHORITY
        and record.get("action_id") == action_id
        and _date(record.get("date")) == review_date
        for record in records
    ):
        raise ValueError("该复习动作今天已经保存")
    return {
        "type": "review",
        "record_schema": "task-review-v2",
        "record_id": f"{action_id}:attempt:{review_date.isoformat()}",
        "date": review_date.isoformat(),
        "authority": ADAPTIVE_REVIEW_AUTHORITY,
        "source_record_id": source_id,
        "task_id": str(source_record.get("task_id") or ""),
        "task_revision": source_record.get("task_revision"),
        "dimension": dimension,
        "stage": stage,
        "interval_days": interval_days,
        "action_id": action_id,
        "action_kind": action_kind,
        "result": result,
        "evidence": [item.strip() for item in evidence],
    }
