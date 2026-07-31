"""Shared Pydantic response and request models."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


def _to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(item[:1].upper() + item[1:] for item in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class SessionResponse(ApiModel):
    csrf_token: str


class TimerStartRequest(ApiModel):
    stop_at: str | None = None
