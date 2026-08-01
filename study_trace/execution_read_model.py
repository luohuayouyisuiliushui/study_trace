"""One read model for the phase-2 catalog and confirmed study records."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

from study_trace.task_projection import project_task_action


def project_execution_read_model(
    catalog: dict,
    confirmed_records: Iterable[dict],
    *,
    today: dt.date,
    readiness: str,
    stop_at: str | None,
    task_override: str | None = None,
    track: str = "required",
    now: dt.datetime | None = None,
) -> dict:
    """Return the one daily action and progress view for executable sources.

    Markdown and historical status files are deliberately absent from this
    interface.  The validated catalog and confirmed records are the complete
    input; source loading remains an adapter concern.
    """
    projection = project_task_action(
        catalog,
        confirmed_records,
        today=today,
        readiness=readiness,
        stop_at=stop_at,
        task_override=task_override,
        track=track,
        now=now,
    )
    return {
        "catalog_revision": str(catalog.get("catalog_revision") or ""),
        "daily_action": projection["current_action"],
        **projection,
    }
