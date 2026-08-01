import datetime as dt

from study_trace.learning_progress import weekly_checkpoint_progress


POLICY = {
    "minimum_done": 10,
    "maximum_done": 12,
    "count_only_confirmed_done": True,
    "reviews_count_toward_target": False,
}


def _record(
    checkpoint_id: str,
    result: str,
    *,
    date: str = "2026-08-01",
    authority: str = "confirmed_closeout_v1",
    outcome: str | None = None,
    session_id: str | None = None,
    record_type: str = "study",
) -> dict:
    return {
        "type": record_type,
        "date": date,
        "authority": authority,
        "task_id": "phase2-t0-01",
        "checkpoint_id": checkpoint_id,
        "checkpoint_results": {checkpoint_id: result},
        "outcome": outcome or result,
        "session_id": session_id or f"session-{checkpoint_id}-{result}",
    }


def test_weekly_progress_counts_checkpoint_result_not_task_level_partial():
    records = [
        _record("cp01", "done", outcome="partial"),
        _record("cp02", "partial"),
        _record("cp03", "deferred"),
        _record("cp04", "blocked"),
    ]

    result = weekly_checkpoint_progress(records, dt.date(2026, 8, 1), POLICY)

    assert result == {
        "period_start": "2026-07-26",
        "period_end": "2026-08-01",
        "done": 1,
        "minimum_done": 10,
        "maximum_done": 12,
        "target_status": "below_target",
        "target_met": False,
        "remaining_to_minimum": 9,
        "remaining_to_maximum": 11,
        "counts": {"done": 1, "partial": 1, "deferred": 1, "blocked": 1},
        "confirmed_records": 4,
        "ignored_legacy": 0,
    }


def test_weekly_progress_excludes_legacy_reviews_duplicates_and_old_records():
    records = [
        _record("cp01", "done", session_id="same-session"),
        _record("cp01", "done", session_id="same-session"),
        _record("cp02", "done", authority="legacy_unverified"),
        _record("cp03", "done", record_type="review"),
        _record("cp04", "done", date="2026-07-25"),
    ]

    result = weekly_checkpoint_progress(records, "2026-08-01", POLICY)

    assert result["done"] == 1
    assert result["confirmed_records"] == 1
    assert result["ignored_legacy"] == 1


def test_weekly_progress_reports_on_and_above_target():
    ten = [_record(f"cp{index:02d}", "done") for index in range(1, 11)]
    thirteen = [_record(f"cp{index:02d}", "done") for index in range(1, 14)]

    assert weekly_checkpoint_progress(ten, "2026-08-01", POLICY)["target_status"] == "on_target"
    above = weekly_checkpoint_progress(thirteen, "2026-08-01", POLICY)
    assert above["target_status"] == "above_target"
    assert above["remaining_to_maximum"] == 0


def test_weekly_progress_rejects_invalid_policy():
    try:
        weekly_checkpoint_progress([], "2026-08-01", {"minimum_done": 12, "maximum_done": 10})
    except ValueError as error:
        assert "policy" in str(error)
    else:  # pragma: no cover - explicit assertion keeps this dependency-free.
        raise AssertionError("invalid policy was accepted")
