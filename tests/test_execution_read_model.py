import datetime as dt

from study_trace.execution_read_model import project_execution_read_model


def test_execution_read_model_exposes_one_daily_action_and_progress_view():
    catalog = {
        "catalog_revision": "test-revision",
        "tasks": [
            {
                "id": "phase2-t0-01",
                "revision": 2,
                "track": "required",
                "execution_model": "checkpoint-closure-v1",
                "checkpoints": [
                    {
                        "id": "phase2-t0-01-cp01",
                        "title": "启动线程",
                        "practice": "独立启动并回收一个线程。",
                    }
                ],
            }
        ],
        "review_policy": {
            "dimensions": ["theory", "practice"],
            "pass_intervals_days": [1, 3, 7, 14, 30],
            "failure_action": "reinforcement",
            "daily_priority_limit": 1,
        },
    }

    view = project_execution_read_model(
        catalog,
        [],
        today=dt.date(2026, 8, 2),
        readiness="normal",
        stop_at=None,
        track="required",
    )

    assert view["catalog_revision"] == "test-revision"
    assert view["daily_action"]["action_id"] == "checkpoint:phase2-t0-01:phase2-t0-01-cp01"
    assert view["progress"]["required"]["total"] == 1
