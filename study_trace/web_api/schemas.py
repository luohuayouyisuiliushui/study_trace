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
    outcome: Literal["done", "partial", "deferred", "blocked"] | None = None
    outcome_summary: str
    blocker: str
    next_action: str | None = None
    support_level: Literal["独立", "查文档", "与 AI 协作"] | None = None
    theory_gate_passed: bool
    theory_notes: str = ""
    prediction: str | None = None
    observation: str | None = None
    conclusion: str | None = None
    generative_help_used: bool | None = None


class OrdinaryRecordRequest(ApiModel):
    confirmed: bool
    type: Literal["study", "rest"] = "study"
    content: str = ""
    duration_hours: float | None = Field(default=None, ge=0)
    category: str = ""
    stuck_point: str = ""
    next_start: str = ""
    blocks: list[int] = Field(default_factory=list)
    sleep_hours: float | None = Field(default=None, ge=0)
    mastery: int | None = Field(default=None, ge=1, le=5)
    material_type: list[str] | None = None
    action_type: list[str] | None = None
    v7_task_ref: str | None = None
    estimate_minutes: int | None = Field(default=None, ge=0)
    outcome: Literal["done", "partial", "deferred", "blocked"] | None = None
    variance_reason: str | None = None
    task_mode: Literal["稳固", "挑战"] | None = None
    support_level: Literal["独立", "查文档", "与 AI 协作"] | None = None
    outcome_summary: str = ""
    evidence: list[str] = Field(default_factory=list)
    blocker: str = ""
    next_checkpoint: str = ""
    notes: str = ""
    rest_reason: str = ""
    record_date: str | None = None


class CorrectionRequest(ApiModel):
    changes: dict
    reason: str = Field(min_length=1)
    confirmed: bool


class GuidedCheckinPreviewRequest(ApiModel):
    answers: dict


class GuidedCheckinSaveRequest(ApiModel):
    answers: dict
    confirmed: bool


class RevocationRequest(ApiModel):
    reason: str = Field(min_length=1)
    checkpoint_confirmation: str = Field(min_length=1)


class ReviewSaveRequest(ApiModel):
    source_record_id: str
    interval_days: int = Field(gt=0)
    dimension: Literal["theory", "practice"] | None = None
    stage: int | None = Field(default=None, ge=0)
    action_kind: Literal["review", "reinforcement"] = "review"
    result: Literal["passed", "failed", "partial", "deferred"]
    evidence: list[str] = Field(min_length=1)
    confirmed: bool
    record_date: str | None = None


class MigrationRequest(ApiModel):
    confirmation: str
