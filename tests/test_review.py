import copy
import datetime as dt

import pytest

from study_trace import storage
from study_trace.review import build_review_record, due_reviews, project_review_queue


POLICY = {"interval_days": [1, 7, 30], "failure_action": "reinforcement"}
POLICY_V2 = {
    "dimensions": ["theory", "practice"],
    "pass_intervals_days": [1, 3, 7, 14, 30],
    "failure_action": "reinforcement",
    "daily_priority_limit": 1,
}


def _source(*, authority: str = "confirmed_closeout_v1") -> dict:
    return {
        "type": "study",
        "record_id": "closeout-1",
        "date": "2026-07-01",
        "authority": authority,
        "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "checkpoint_results": {"phase2-t0-01-cp01": "done"},
        "outcome": "partial",
    }


def test_due_reviews_follow_the_1_7_30_day_schedule():
    source = _source()

    day_one = due_reviews([source], dt.date(2026, 7, 2), POLICY)
    day_seven = due_reviews([source], dt.date(2026, 7, 8), POLICY)
    day_thirty = due_reviews([source], dt.date(2026, 7, 31), POLICY)

    assert [(item["interval_days"], item["due_date"]) for item in day_one] == [(1, "2026-07-02")]
    assert [item["interval_days"] for item in day_seven] == [1, 7]
    assert [item["interval_days"] for item in day_thirty] == [1, 7, 30]


def test_passed_review_removes_only_its_interval_from_the_queue():
    source = _source()
    passed = build_review_record(
        source,
        1,
        "passed",
        ["闭卷解释了 join 的职责"],
        confirmed=True,
        reviewed_on="2026-07-02",
        existing_records=[],
        policy=POLICY,
    )

    queue = due_reviews([passed, source], "2026-07-08", POLICY)

    assert [item["interval_days"] for item in queue] == [7]


def test_failed_review_creates_reinforcement_without_rewriting_source():
    source = _source()
    before = copy.deepcopy(source)
    failed = build_review_record(
        source,
        1,
        "failed",
        ["把 join 错说成固定打印顺序"],
        confirmed=True,
        reviewed_on="2026-07-02",
        existing_records=[],
        policy=POLICY,
    )

    queue = due_reviews([failed, source], "2026-07-03", POLICY)

    assert source == before
    assert queue == [{
        "id": "reinforcement:closeout-1:1",
        "kind": "reinforcement",
        "source_record_id": "closeout-1",
        "task_id": "phase2-t0-01",
        "checkpoint_id": "phase2-t0-01-cp01",
        "interval_days": 1,
        "due_date": "2026-07-02",
        "overdue_days": 1,
        "failed_review_id": "review:closeout-1:1",
    }]


def test_legacy_source_is_not_scheduled_or_accepted():
    legacy = _source(authority="legacy_unverified")

    assert due_reviews([legacy], "2026-08-01", POLICY) == []
    with pytest.raises(ValueError, match="confirmed"):
        build_review_record(
            legacy, 1, "passed", ["recall"], confirmed=True,
            existing_records=[], policy=POLICY,
        )


def test_revoked_legacy_source_is_not_scheduled():
    from study_trace.audit_events import append_revocation

    source = _source()
    revocation = append_revocation(source, "recheck", records=[source])

    assert due_reviews([source, revocation], "2026-07-02", POLICY) == []


def test_review_requires_confirmation_and_rejects_duplicate_interval():
    source = _source()
    with pytest.raises(ValueError, match="确认"):
        build_review_record(
            source, 1, "passed", ["recall"], confirmed=False,
            existing_records=[], policy=POLICY,
        )
    first = build_review_record(
        source, 1, "passed", ["recall"], confirmed=True,
        existing_records=[], policy=POLICY,
    )
    with pytest.raises(ValueError, match="重复"):
        build_review_record(
            source, 1, "passed", ["again"], confirmed=True,
            existing_records=[first], policy=POLICY,
        )


def test_storage_appends_review_once_and_preserves_source_record(tmp_path):
    source = _source()
    storage.save_all([source])
    review = build_review_record(
        source, 1, "passed", ["闭卷复述"], confirmed=True,
        existing_records=storage.load_all(), policy=POLICY,
    )

    saved = storage.add_record(review, record_date="2026-07-02")

    assert saved["type"] == "review"
    assert storage.load_all()[1] == source
    with pytest.raises(ValueError, match="复习记录已存在"):
        storage.add_record(review, record_date="2026-07-02")


def test_review_cli_dispatches_as_a_top_level_command(monkeypatch):
    import study_trace.__main__ as cli

    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_cmd_review", lambda argv: calls.append(list(argv)))

    cli.main(["review", "list", "--json"])

    assert calls == [["list", "--json"]]


def _v2_source(**overrides) -> dict:
    return {
        "type": "study",
        "record_id": "attempt-t0-01",
        "record_schema": "task-attempt-v2",
        "authority": "confirmed_closeout_v2",
        "task_id": "phase2-t0-01",
        "task_revision": 2,
        "catalog_revision": "phase2-pilot.1",
        "execution_model": "task-capability-v1",
        "action_id": "task:phase2-t0-01:r2:capability-gate",
        "date": "2026-08-01",
        "theory_result": "passed",
        "practice_result": "passed",
        "evidence_level": "independent",
        "generative_help_used": False,
        "evidence_facts": {},
        "outcome": "done",
        **overrides,
    }


def _v2_review(
    dimension: str,
    result: str,
    *,
    reviewed_on: str = "2026-08-02",
    stage: int = 0,
    action_kind: str = "review",
) -> dict:
    return {
        "type": "review",
        "record_id": f"{action_kind}-{dimension}-{reviewed_on}",
        "record_schema": "task-review-v2",
        "authority": "confirmed_review_v2",
        "source_record_id": "attempt-t0-01",
        "task_id": "phase2-t0-01",
        "task_revision": 2,
        "dimension": dimension,
        "stage": stage,
        "interval_days": POLICY_V2["pass_intervals_days"][stage],
        "action_id": f"{action_kind}:attempt-t0-01:{dimension}:s{stage}",
        "action_kind": action_kind,
        "result": result,
        "evidence": ["闭卷复现"],
        "date": reviewed_on,
    }


def test_v2_theory_and_practice_advance_independently():
    queue = project_review_queue(
        [_v2_source()], POLICY_V2, dt.date(2026, 8, 2)
    )

    assert {item["dimension"] for item in queue} == {"theory", "practice"}
    assert all(item["stage"] == 0 and item["interval_days"] == 1 for item in queue)
    assert {item["id"] for item in queue} == {
        "review:attempt-t0-01:theory:s0",
        "review:attempt-t0-01:practice:s0",
    }


def test_pass_advances_to_three_days_and_failure_reinforces_only_one_dimension():
    queue = project_review_queue(
        [
            _v2_source(),
            _v2_review("theory", "passed"),
            _v2_review("practice", "failed"),
        ],
        POLICY_V2,
        dt.date(2026, 8, 5),
    )

    theory = next(item for item in queue if item["dimension"] == "theory")
    practice = next(item for item in queue if item["dimension"] == "practice")
    assert theory["interval_days"] == 3
    assert theory["stage"] == 1
    assert theory["kind"] == "review"
    assert practice["kind"] == "reinforcement"
    assert practice["stage"] == 0


def test_one_v2_review_attempt_consumes_the_daily_priority_limit():
    queue = project_review_queue(
        [_v2_source(), _v2_review("practice", "failed")],
        POLICY_V2,
        dt.date(2026, 8, 2),
    )

    assert queue
    assert all(item["processed_today"] is True for item in queue)


def test_passing_reinforcement_restarts_that_dimension_at_one_day():
    queue = project_review_queue(
        [
            _v2_source(),
            _v2_review("practice", "failed"),
            _v2_review(
                "practice",
                "passed",
                reviewed_on="2026-08-03",
                action_kind="reinforcement",
            ),
        ],
        POLICY_V2,
        dt.date(2026, 8, 4),
    )

    practice = next(item for item in queue if item["dimension"] == "practice")
    assert practice["kind"] == "review"
    assert practice["stage"] == 0
    assert practice["interval_days"] == 1
    assert practice["due_date"] == "2026-08-04"


def test_build_v2_review_record_preserves_dimension_and_action_identity():
    source = _v2_source(practice_result="partial")
    record = build_review_record(
        source,
        1,
        "passed",
        ["闭卷解释通过"],
        confirmed=True,
        existing_records=[source],
        policy=POLICY_V2,
        reviewed_on="2026-08-02",
        dimension="theory",
        stage=0,
        action_kind="review",
    )

    assert record["authority"] == "confirmed_review_v2"
    assert record["record_schema"] == "task-review-v2"
    assert record["action_id"] == "review:attempt-t0-01:theory:s0"
    assert record["dimension"] == "theory"


def test_storage_accepts_both_v2_dimensions_on_separate_days():
    source = _v2_source()
    practice = build_review_record(
        source,
        1,
        "passed",
        ["实践独立复现"],
        confirmed=True,
        existing_records=[source],
        policy=POLICY_V2,
        reviewed_on="2026-08-02",
        dimension="practice",
        stage=0,
    )
    theory = build_review_record(
        source,
        1,
        "passed",
        ["理论闭卷通过"],
        confirmed=True,
        existing_records=[source, practice],
        policy=POLICY_V2,
        reviewed_on="2026-08-03",
        dimension="theory",
        stage=0,
    )

    storage.save_all([source])
    storage.add_record(practice, record_date="2026-08-02")
    storage.add_record(theory, record_date="2026-08-03")

    saved = storage.load_all()
    assert {item.get("dimension") for item in saved[:2]} == {"practice", "theory"}


def test_application_service_saves_the_projected_v2_review_action(monkeypatch):
    from study_trace.application import records as service
    from study_trace import daily_plan

    source = _v2_source(practice_result="partial")
    storage.save_all([source])
    monkeypatch.setattr(
        daily_plan,
        "load_catalog",
        lambda _path=None: {
            "schema_version": 4,
            "review_policy": POLICY_V2,
            "tasks": [{"id": "phase2-t0-01", "revision": 2}],
        },
    )

    saved = service.save_review(
        {
            "source_record_id": source["record_id"],
            "interval_days": 1,
            "dimension": "theory",
            "stage": 0,
            "action_kind": "review",
            "result": "passed",
            "evidence": ["闭卷口述通过"],
            "record_date": "2026-08-02",
            "confirmed": True,
        }
    )

    assert saved["authority"] == "confirmed_review_v2"
    assert saved["action_id"] == "review:attempt-t0-01:theory:s0"


def test_v2_queue_uses_current_task_revisions_not_catalog_revision():
    current = _v2_source(task_revision=2)
    stale = _v2_source(record_id="attempt-r1", task_revision=1)

    queue = project_review_queue(
        [current, stale],
        POLICY_V2,
        dt.date(2026, 8, 2),
        current_task_revisions={"phase2-t0-01": 2},
    )

    assert {item["source_record_id"] for item in queue} == {"attempt-t0-01"}


def test_v2_queue_filters_sources_absent_from_current_catalog():
    record = _v2_source(task_id="phase2-t0-99")

    queue = project_review_queue(
        [record],
        POLICY_V2,
        dt.date(2026, 8, 2),
        current_task_revisions={"phase2-t0-01": 2},
    )

    assert queue == []


def test_v2_queue_accepts_stale_catalog_revision_with_current_task_revision():
    record = _v2_source(catalog_revision="phase2-pilot.0")

    queue = project_review_queue(
        [record],
        POLICY_V2,
        dt.date(2026, 8, 2),
        current_task_revisions={"phase2-t0-01": 2},
    )

    assert {item["source_record_id"] for item in queue} == {"attempt-t0-01"}


def test_partial_and_deferred_requeue_next_day_keeping_stage_and_action_kind():
    for action_kind in ("review", "reinforcement"):
        queue = project_review_queue(
            [
                _v2_source(),
                _v2_review(
                    "theory", "partial", reviewed_on="2026-08-02",
                    stage=1, action_kind=action_kind,
                ),
            ],
            POLICY_V2,
            dt.date(2026, 8, 4),
        )
        theory = next(item for item in queue if item["dimension"] == "theory")
        assert theory["kind"] == action_kind
        assert theory["stage"] == 1
        assert theory["due_date"] == "2026-08-03"
        assert "failed_review_id" not in theory


def test_only_failed_review_enters_reinforcement():
    queue = project_review_queue(
        [
            _v2_source(),
            _v2_review("theory", "failed", reviewed_on="2026-08-02"),
        ],
        POLICY_V2,
        dt.date(2026, 8, 3),
    )
    theory = next(item for item in queue if item["dimension"] == "theory")
    assert theory["kind"] == "reinforcement"
    assert theory["failed_review_id"]


def test_build_v2_review_record_accepts_only_the_first_unprocessed_action():
    source = _v2_source()
    with pytest.raises(ValueError, match="首个"):
        build_review_record(
            source, 1, "passed", ["闭卷"], confirmed=True,
            existing_records=[source], policy=POLICY_V2,
            reviewed_on="2026-08-02", dimension="theory", stage=0,
        )
    first = build_review_record(
        source, 1, "passed", ["独立复现"], confirmed=True,
        existing_records=[source], policy=POLICY_V2,
        reviewed_on="2026-08-02", dimension="practice", stage=0,
    )
    assert first["action_id"] == "review:attempt-t0-01:practice:s0"


def test_application_due_reviews_passes_current_task_revisions(monkeypatch):
    from study_trace.application import records as service
    from study_trace import daily_plan

    storage.save_all([
        _v2_source(task_revision=2),
        _v2_source(record_id="attempt-r1", task_revision=1),
    ])
    captured: dict = {}
    monkeypatch.setattr(
        daily_plan,
        "load_catalog",
        lambda _path=None: captured.setdefault(
            "catalog",
            {
                "schema_version": 4,
                "review_policy": POLICY_V2,
                "tasks": [{"id": "phase2-t0-01", "revision": 2}],
            },
        ),
    )

    queue = service.due_reviews(today=dt.date(2026, 8, 2))

    assert {item["source_record_id"] for item in queue} == {"attempt-t0-01"}


def test_revoked_v2_source_does_not_generate_review_actions():
    from study_trace.audit_events import append_revocation

    source = _v2_source()
    revocation = append_revocation(source, "recheck", records=[source])

    assert project_review_queue(
        [source, revocation],
        POLICY_V2,
        dt.date(2026, 8, 2),
        current_task_revisions={source["task_id"]: source["task_revision"]},
    ) == []
