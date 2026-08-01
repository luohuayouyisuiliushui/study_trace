from pathlib import Path

from study_trace import storage
from tools.smoke_learning_loop import run_smoke


def test_t0_capability_pilot_closes_once_and_schedules_two_reviews(tmp_path: Path):
    original_data_dir = storage.get_data_dir()

    result = run_smoke(tmp_path, today="2026-08-01")

    assert result["canonical_schema_version"] == 5
    assert result["runtime_schema_version"] == 4
    assert result["projection_hash_matches"] is True
    assert result["initial_action_id"] == (
        "task:phase2-t0-01:r2:capability-gate"
    )
    assert result["session"]["state"] == "stopped"
    assert result["session"]["action_id"] == result["initial_action_id"]
    assert result["record"]["evidence_facts"]["schema"] == "task-evidence-v2"
    assert result["record"]["authority"] == "confirmed_closeout_v2"
    assert result["next_task_id"] == "phase2-t0-02"
    assert result["next_execution_model"] == "checkpoint-closure-v1"
    assert set(result["review_dimensions"]) == {"theory", "practice"}
    assert result["record_count"] == 1
    assert Path(result["canonical_path"]).is_relative_to(tmp_path)
    assert Path(result["runtime_path"]).is_relative_to(tmp_path)
    assert Path(result["workspace_root"]).is_relative_to(tmp_path)
    assert storage.get_data_dir() == original_data_dir
