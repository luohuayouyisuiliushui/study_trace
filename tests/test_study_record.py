from study_trace.study_record import (
    RETIRED_STATUS_FIELDS,
    build_study_record,
    daily_log_projection,
    normalize_study_record,
)


def test_build_assigns_identity_and_detaches_mutable_values():
    source = {
        "content": "TCP",
        "blocks": [1],
        "evidence": ["evidence/run.txt"],
        "checkpoint_results": {"cp1": "done"},
    }
    record = build_study_record(source)

    source["blocks"].append(2)
    source["checkpoint_results"]["cp2"] = "partial"
    assert record["type"] == "study"
    assert record["record_id"]
    assert record["blocks"] == [1]
    assert record["checkpoint_results"] == {"cp1": "done"}


def test_normalize_removes_every_retired_status_field():
    legacy = {"type": "study", "content": "TCP"}
    legacy.update({field: "legacy" for field in RETIRED_STATUS_FIELDS})
    normalized = normalize_study_record(legacy)

    assert RETIRED_STATUS_FIELDS.isdisjoint(normalized)
    assert normalized["content"] == "TCP"


def test_daily_projection_uses_outcome_without_status():
    projected = daily_log_projection(
        {"status": "流畅", "outcome": "partial", "outcome_summary": "完成一半"}
    )
    assert projected["outcome"] == "partial"
    assert "status" not in projected
