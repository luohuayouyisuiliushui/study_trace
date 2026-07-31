"""Application service for building the current daily execution card."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from study_trace.daily_plan import DailyPlanError, build_daily_plan


def get_daily_plan(
    *,
    date: dt.date | str | None = None,
    readiness: str | None = None,
    stop_at: str | None = None,
    task_override: str | None = None,
    track: str = "required",
    catalog_path: Path | str | None = None,
    records: list[dict] | None = None,
    assistant_plan: dict | None = None,
    work_root: Path | str | None = None,
) -> dict:
    """Return the structured daily plan without transport formatting."""
    return build_daily_plan(
        date=date,
        readiness=readiness,
        stop_at=stop_at,
        task_override=task_override,
        track=track,
        catalog_path=catalog_path,
        records=records,
        assistant_plan=assistant_plan,
        work_root=work_root,
    )


def require_current_card(plan: dict) -> dict:
    """Return the only executable card or fail closed."""
    cards = plan.get("cards") or []
    if plan.get("state") != "ready" or not cards:
        raise DailyPlanError(plan.get("message") or "当前没有可执行检查点")
    return cards[0]
