"""Shared Pydantic response and request models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from study_trace import green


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


class EvidenceWriteRequest(ApiModel):
    text: str = Field(max_length=green.MAX_EVIDENCE_CHARS)


class CloseoutPrepareRequest(ApiModel):
    use_ai: bool = True


class CloseoutConfirmRequest(ApiModel):
    confirmed: bool
    outcome: Literal["done", "partial", "deferred", "blocked"]
    outcome_summary: str
    blocker: str
    support_level: Literal["独立", "查文档", "与 AI 协作"] | None = None
    theory_gate_passed: bool
    theory_notes: str = ""
