import pytest

from study_trace import execution


def _task(task_id="phase2-t0-01", track="required"):
    return {
        "id": task_id,
        "track": track,
        "checkpoints": [
            {"id": f"{task_id}-cp01", "title": "one"},
            {"id": f"{task_id}-cp02", "title": "two"},
        ],
    }


def _capability_task(revision=2):
    task = _task()
    task.update({
        "revision": revision,
        "execution_model": "task-capability-v1",
        "entry_policy": "quick-revalidation-v1",
    })
    return task


def _task_attempt(
    *,
    task_revision=2,
    theory_result="passed",
    practice_result="passed",
    evidence_level="independent",
    outcome="done",
):
    return {
        "type": "study",
        "record_schema": "task-attempt-v2",
        "authority": "confirmed_closeout_v2",
        "task_id": "phase2-t0-01",
        "task_revision": task_revision,
        "theory_result": theory_result,
        "practice_result": practice_result,
        "evidence_level": evidence_level,
        "outcome": outcome,
    }


def test_done_outcome_without_all_checkpoints_cannot_skip_task():
    task = _task()
    records = [{
        "authority": "confirmed_closeout_v1",
        "task_id": task["id"],
        "outcome": "done",
        "checkpoint_results": {f"{task['id']}-cp01": "done"},
    }]
    assert execution.task_is_done(task, records) is False
    assert execution.select_current([task], records)["checkpoint"]["id"].endswith("cp02")


def test_all_checkpoints_plus_done_closes_task():
    task = _task()
    records = [{
        "authority": "confirmed_closeout_v1",
        "task_id": task["id"],
        "outcome": "done",
        "checkpoint_results": {
            f"{task['id']}-cp01": "done",
            f"{task['id']}-cp02": "done",
        },
    }]
    assert execution.task_is_done(task, records) is True
    assert execution.select_current([task], records)["complete"] is True


def test_enhancement_progress_does_not_affect_required_cursor():
    required = _task()
    enhancement = _task("phase2-t4-01", "enhancement")
    cursor = execution.select_current([required, enhancement], [], track="required")
    assert cursor["task"]["id"] == required["id"]


def test_task_override_cannot_skip_the_authoritative_task_order():
    first = _task("phase2-t0-01")
    second = _task("phase2-t0-02")

    with pytest.raises(ValueError, match="当前任务"):
        execution.select_current(
            [first, second], [], task_override=second["id"], track="required"
        )

    cursor = execution.select_current(
        [first, second], [], task_override=first["id"], track="required"
    )
    assert cursor["task"]["id"] == first["id"]


def test_checkpoint_state_and_transition_own_record_interpretation():
    task = _task()
    records = [{
        "authority": "confirmed_closeout_v1",
        "task_id": task["id"],
        "outcome": "partial",
        "checkpoint_results": {f"{task['id']}-cp01": "done"},
    }]

    state = execution.checkpoint_state(task, records)
    assert state == {
        "task_id": task["id"],
        "checkpoint_ids": [f"{task['id']}-cp01", f"{task['id']}-cp02"],
        "completed_checkpoint_ids": [f"{task['id']}-cp01"],
        "current_checkpoint_id": f"{task['id']}-cp02",
        "complete": False,
    }
    transition = execution.checkpoint_transition(
        task, records, f"{task['id']}-cp02", "done"
    )
    assert transition == {
        "checkpoint_result": "done",
        "next_checkpoint_id": "",
        "effective_outcome": "done",
    }


def test_catalog_state_projects_cursor_and_checkpoint_progress_once():
    required = _task()
    enhancement = _task("phase2-t4-01", "enhancement")
    records = [{
        "authority": "confirmed_closeout_v1",
        "task_id": required["id"],
        "outcome": "partial",
        "checkpoint_results": {f"{required['id']}-cp01": "done"},
    }]

    state = execution.catalog_state([required, enhancement], records)

    assert state["cursor"]["checkpoint"]["id"] == f"{required['id']}-cp02"
    assert state["progress"]["required"]["done"] == 0
    assert state["track_progress"] == {
        "tasks_done": 0,
        "tasks_total": 1,
        "checkpoints_done": 1,
        "checkpoints_total": 2,
        "complete": False,
    }


def test_legacy_done_fields_cannot_advance_the_checkpoint_cursor():
    task = _task()
    legacy = {
        "task_id": task["id"],
        "outcome": "done",
        "checkpoint_results": {f"{task['id']}-cp01": "done"},
        "completed_checkpoints": [f"{task['id']}-cp02"],
    }

    state = execution.checkpoint_state(task, [legacy])

    assert state["completed_checkpoint_ids"] == []
    assert state["current_checkpoint_id"] == f"{task['id']}-cp01"
    assert state["complete"] is False


def test_explicit_legacy_marker_still_cannot_advance_progress():
    task = _task()
    legacy = {
        "authority": "legacy_unverified",
        "task_id": task["id"],
        "outcome": "done",
        "checkpoint_results": {f"{task['id']}-cp01": "done"},
    }

    assert execution.completed_checkpoint_ids([legacy], task["id"]) == set()


def test_capability_state_ignores_v1_credit_and_old_task_revision():
    task = _capability_task()
    records = [
        {
            "authority": "confirmed_closeout_v1",
            "task_id": task["id"],
            "outcome": "done",
            "checkpoint_results": {f"{task['id']}-cp01": "done"},
        },
        _task_attempt(task_revision=1),
    ]

    state = execution.project_task_state(task, records)

    assert state["theory_state"] == "not_passed"
    assert state["practice_state"] == "unverified"
    assert state["revalidation_candidate"] is True
    assert state["complete"] is False
    assert execution.task_is_done(task, records) is False


def test_capability_state_requires_independent_practice_and_theory():
    task = _capability_task()
    practice_only = _task_attempt(theory_result="failed", outcome="partial")

    state = execution.project_task_state(task, [practice_only])

    assert state["theory_state"] == "not_passed"
    assert state["practice_state"] == "independent"
    assert state["complete"] is False

    completed = execution.project_task_state(task, [_task_attempt()])
    assert completed["theory_state"] == "passed"
    assert completed["practice_state"] == "independent"
    assert completed["complete"] is True
    assert execution.task_is_done(task, [_task_attempt()]) is True


def test_capability_cursor_does_not_derive_checkpoint_progress():
    task = _capability_task()

    cursor = execution.select_current([task], [])
    progress = execution.track_progress([task], [], track="required")

    assert cursor["task"]["id"] == task["id"]
    assert cursor["checkpoint"] is None
    assert cursor["completed_checkpoints"] == []
    assert progress["tasks_done"] == 0
    assert progress["tasks_total"] == 1
    assert "checkpoints_done" not in progress
