"""Application service for the current-checkpoint focus timer."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from study_trace import session_timer
from study_trace.application.daily import get_daily_plan, require_current_card


def start_current_timer(
    *,
    stop_at: str | None = None,
    date: dt.date | str | None = None,
    readiness: str | None = None,
    track: str = "required",
    catalog_path: Path | str | None = None,
    records: list[dict] | None = None,
    assistant_plan: dict | None = None,
    work_root: Path | str | None = None,
) -> dict:
    """Start a timer derived from the server-side current execution card."""
    plan = get_daily_plan(
        stop_at=stop_at,
        date=date,
        readiness=readiness,
        track=track,
        catalog_path=catalog_path,
        records=records,
        assistant_plan=assistant_plan,
        work_root=work_root,
    )
    card = require_current_card(plan)
    return session_timer.start(
        card["id"],
        card["current_checkpoint"]["id"],
        stop_at=stop_at,
    )


def pause_timer() -> dict:
    return session_timer.pause()


def resume_timer() -> dict:
    return session_timer.resume()


def stop_timer() -> dict:
    return session_timer.stop()


def get_timer_status() -> dict:
    return session_timer.status()
