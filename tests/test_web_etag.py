from __future__ import annotations

from pathlib import Path

import pytest


def test_resource_etag_changes_only_when_file_content_changes(tmp_path: Path):
    from study_trace.web_api.etag import resource_etag

    path = tmp_path / "state.json"
    path.write_text('{"version": 1}', encoding="utf-8")
    first = resource_etag(path)

    path.touch()
    assert resource_etag(path) == first

    path.write_text('{"version": 2}', encoding="utf-8")
    assert resource_etag(path) != first


def test_resource_etag_distinguishes_missing_and_empty_files(tmp_path: Path):
    from study_trace.web_api.etag import resource_etag

    path = tmp_path / "state.json"
    missing = resource_etag(path)
    path.write_bytes(b"")

    assert resource_etag(path) != missing


def test_require_if_match_accepts_only_current_etag(tmp_path: Path):
    from study_trace.web_api.etag import require_if_match, resource_etag

    path = tmp_path / "state.json"
    path.write_text("state", encoding="utf-8")
    current = resource_etag(path)

    assert require_if_match(current, current) is None


@pytest.mark.parametrize("provided", [None, "", '"stale"', "*"])
def test_require_if_match_rejects_missing_or_stale_values(provided):
    from study_trace.web_api.etag import StateConflict, require_if_match

    with pytest.raises(StateConflict) as captured:
        require_if_match(provided, '"current"')

    assert captured.value.current_etag == '"current"'


def test_value_etag_is_stable_for_equivalent_mapping_order():
    from study_trace.web_api.etag import value_etag

    first = value_etag({"state": "ready", "inputs": {"stop_at": None, "readiness": "low"}})
    second = value_etag({"inputs": {"readiness": "low", "stop_at": None}, "state": "ready"})

    assert first == second
