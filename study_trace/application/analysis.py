"""Transport-neutral read models and Web-scoped report exports."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from study_trace import analyze, plan_progress, storage
from study_trace.audit_events import effective_records


def _records() -> list[dict]:
    return effective_records(storage.load_all())


def overview(days: int | None = None) -> dict:
    records = _records()
    if days is not None:
        today = dt.date.today()
        records = analyze.records_in_range(
            records,
            (today - dt.timedelta(days=days)).isoformat(),
            (today + dt.timedelta(days=1)).isoformat(),
        )
    return analyze.get_overview(records=records)


def weekly() -> dict:
    return analyze.get_weekly(records=_records())


def monthly() -> dict:
    return analyze.get_monthly(records=_records())


def trends() -> dict:
    return analyze.get_trends(records=_records())


def summary() -> dict:
    return analyze.build_summary(records=_records())


def syllabus() -> dict:
    return analyze.get_syllabus()


def plan() -> dict:
    return plan_progress.get_plan_progress(records=_records())


def plan_check(source_dir: str | None = None) -> dict:
    return plan_progress.check_plan_mirror(source_dir=source_dir)


def report_text() -> str:
    return analyze.get_report(records=_records())


def report() -> tuple[str, Path]:
    text = report_text()
    destination = storage.get_data_dir() / "exports"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"study_report_{dt.datetime.now():%Y%m%d_%H%M%S}.md"
    path.write_text(text, encoding="utf-8")
    return text, path


def plan_export_text() -> str:
    return plan_progress.export_plan_markdown()


def plan_export() -> tuple[str, Path]:
    text = plan_export_text()
    destination = storage.get_data_dir() / "exports"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"plan_{dt.datetime.now():%Y%m%d_%H%M%S}.md"
    path.write_text(text, encoding="utf-8")
    return text, path
