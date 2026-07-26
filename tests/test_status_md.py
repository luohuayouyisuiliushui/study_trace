"""Tests for status_md module."""
import datetime

import pytest
from pathlib import Path
from unittest.mock import patch

import study_trace.status_md as sm


@pytest.fixture
def temp_status(tmp_path: Path):
    """Temp STATUS.md path."""
    return tmp_path / "STATUS.md"


def test_parse_status_empty(temp_status):
    """Empty file returns empty dict."""
    temp_status.write_text("", encoding="utf-8")
    result = sm.parse_status_md(temp_status)
    assert result == {}


def test_parse_status_entries(temp_status):
    """Parse standard STATUS.md format."""
    content = """## 2026-07-17（启动日）

Must：完成 TCP echo
Should：用 ss 查看端口

---

Done：完成了
Green：跑通了
Blocked：无
Next：多进程
"""
    temp_status.write_text(content, encoding="utf-8")
    result = sm.parse_status_md(temp_status)
    assert "2026-07-17" in result
    entry = result["2026-07-17"]
    assert entry["must"] == "完成 TCP echo"
    assert entry["done"] == "完成了"
    assert entry["green"] == "跑通了"
    assert entry["next"] == "多进程"


def test_upsert_new_entry(temp_status):
    """upsert creates new entry when file doesn't exist."""
    sm.upsert_status_entry(temp_status, "2026-07-17", {
        "must": "Test must",
        "should": "Test should",
        "done": "Test done",
    })
    content = temp_status.read_text(encoding="utf-8")
    assert "2026-07-17" in content
    assert "Test must" in content


def test_upsert_update_existing(temp_status):
    """upsert updates existing entry without overwriting."""
    # Create initial entry
    sm.upsert_status_entry(temp_status, "2026-07-17", {
        "must": "First must",
        "done": "First done",
    })
    # Update
    sm.upsert_status_entry(temp_status, "2026-07-17", {
        "done": "Updated done",
        "blocked": "New blocked",
    })
    content = temp_status.read_text(encoding="utf-8")
    assert "First must" in content  # original field preserved
    assert "Updated done" in content
    assert "New blocked" in content


def test_upsert_backfill_inserts_entry_in_date_order(temp_status):
    temp_status.write_text(
        "# STATUS\n\n"
        "## 2026-07-24\n\nMust：later\n\n---\n\nDone：\nGreen：\nBlocked：\nNext：\n\n"
        "## 2026-07-25\n\nMust：latest\n\n---\n\nDone：\nGreen：\nBlocked：\nNext：\n",
        encoding="utf-8",
    )

    sm.upsert_status_entry(temp_status, "2026-07-23", {"done": "backfilled"})

    content = temp_status.read_text(encoding="utf-8")
    assert content.index("## 2026-07-23") < content.index("## 2026-07-24")
    assert content.index("## 2026-07-24") < content.index("## 2026-07-25")


def test_upsert_invalidates_the_written_status_cache_entry(temp_status):
    temp_status.write_text(
        "## 2026-07-17\n\nDone：Before update\n", encoding="utf-8"
    )

    assert sm.parse_status_md(temp_status)["2026-07-17"]["done"] == "Before update"

    sm.upsert_status_entry(temp_status, "2026-07-17", {"done": "After update"})

    assert sm.parse_status_md(temp_status)["2026-07-17"]["done"] == "After update"


def test_get_status_path_candidates():
    """get_status_path returns something or None."""
    # Should check candidates without crashing
    result = sm.get_status_path()
    # May be None if none exist, that's OK
    assert result is None or isinstance(result, Path)


def test_default_status_path_is_isolated_by_test_fixture(tmp_path):
    expected = tmp_path / "STATUS.md"

    assert sm.get_status_path() == expected
    sm.write_today_review(done="fixture-isolated")

    assert expected.exists()
    assert sm.parse_status_md(expected)[datetime.date.today().isoformat()]["done"] == "fixture-isolated"


def test_upsert_empty_fields_noop(temp_status):
    """upsert with all empty fields writes nothing."""
    sm.upsert_status_entry(temp_status, "2026-07-17", {})
    assert not temp_status.exists()  # nothing written


def test_review_and_next_plan_use_explicit_record_date(temp_status):
    sm.write_today_review(
        done="Completed from backfill",
        path=temp_status,
        date_str="2026-07-01",
    )
    sm.write_tomorrow_plan(
        must="Next task from backfill",
        path=temp_status,
        base_date="2026-07-01",
    )

    entries = sm.parse_status_md(temp_status)
    assert entries["2026-07-01"]["done"] == "Completed from backfill"
    assert entries["2026-07-02"]["must"] == "Next task from backfill"


def test_must_comparison_does_not_infer_done_from_done_text():
    with patch.object(sm, "get_today_entry", return_value={
        "must": "完成 Must",
        "done": "写了一部分收尾",
    }), patch.object(sm, "_get_must_status_for_date", return_value=None):
        result = sm.compare_plan_vs_actual(Path("unused"))

    assert result["must_status"] is None
    assert result["must_done"] is None


def test_must_comparison_uses_explicit_status():
    with patch.object(sm, "get_today_entry", return_value={
        "must": "完成 Must",
        "done": "有收尾",
    }), patch.object(sm, "_get_must_status_for_date", return_value="partial"):
        result = sm.compare_plan_vs_actual(Path("unused"))

    assert result["must_status"] == "partial"
    assert result["must_done"] is False


def test_explicit_must_status_comes_from_latest_record():
    records = [
        {
            "type": "study", "date": "2026-07-17",
            "created_at": "2026-07-17 20:00:00", "must_status": "partial",
        },
        {
            "type": "study", "date": "2026-07-17",
            "created_at": "2026-07-17 21:00:00", "must_status": "done",
        },
    ]
    assert sm._get_must_status_for_date("2026-07-17", records) == "done"
