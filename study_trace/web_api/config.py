"""Configuration for the loopback-only study_trace Web service."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WebSettings:
    host: str = "127.0.0.1"
    port: int = 5280
    environment: str = "production"
    enforce_loopback: bool = True

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "WebSettings":
        values = os.environ if env is None else env
        raw_port = values.get("STUDY_TRACE_PORT", "5280")
        try:
            port = int(raw_port)
        except ValueError as error:
            raise ValueError("STUDY_TRACE_PORT 必须是整数") from error
        if not 1 <= port <= 65535:
            raise ValueError("STUDY_TRACE_PORT 必须在 1 到 65535 之间")
        environment = values.get("STUDY_TRACE_ENV", "production").strip().lower()
        if environment not in {"production", "development"}:
            raise ValueError("STUDY_TRACE_ENV 必须是 production 或 development")
        return cls(port=port, environment=environment)

    @property
    def origin(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        if self.environment == "development":
            return (self.origin, "http://127.0.0.1:5173")
        return (self.origin,)
