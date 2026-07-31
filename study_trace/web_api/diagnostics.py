"""Bounded, browser-safe diagnostics for local service failures."""

from __future__ import annotations

from collections import deque
from typing import Any


def initialize(app: Any) -> None:
    app.state.recent_service_errors = deque(maxlen=20)


def record(app: Any, *, request_id: str, code: str, status: int) -> None:
    errors = getattr(app.state, "recent_service_errors", None)
    if errors is not None:
        errors.append({"request_id": request_id, "code": code, "status": status})


def recent(app: Any) -> list[dict[str, str | int]]:
    return list(getattr(app.state, "recent_service_errors", ()))
