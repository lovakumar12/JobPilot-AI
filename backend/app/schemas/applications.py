"""Pydantic schemas for application preparation, answers, logs, and tracking."""

from datetime import datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field

VALID_APPLICATION_STATUS = Literal[
    "DISCOVERED",
    "DATE_VERIFIED",
    "MATCHED",
    "PREPARED",
    "READY_TO_SUBMIT",
    "SUBMITTED",
    "CONFIRMED",
    "FAILED",
    "MANUAL_ACTION_REQUIRED",
    "REJECTED",
    "WITHDRAWN",
]


class ExtraQuestionPayload(BaseModel):
    field_name: str = Field(min_length=1, max_length=120)
    question_label: str = Field(min_length=1, max_length=500)
    required: bool = True


class PrepareApplicationRequest(BaseModel):
    """Options for preparing a tailored application packet."""

    use_llm: bool = False
    extra_questions: list[ExtraQuestionPayload] = Field(default_factory=list)


class PrepareShortlistRequest(BaseModel):
    """Batch-prepare top matched jobs within MAX_TAILORED_RESUMES_PER_SEARCH."""

    min_score: float = Field(default=70.0, ge=0.0, le=100.0)
    use_llm: bool = False


class AnswerUpdateItem(BaseModel):
    field_name: str
    answer_value: str
    save_to_vault: bool = True


class UpdateApplicationAnswersRequest(BaseModel):
    """Supply missing answers and re-evaluate eligibility."""

    answers: list[AnswerUpdateItem]


class TailoredDocumentResponse(BaseModel):
    id: uuid.UUID
    doc_type: str
    content_text: str
    signed_download_url: str
    llm_generated: bool
    created_at: datetime


class ApplicationAnswerResponse(BaseModel):
    id: uuid.UUID
    field_name: str
    question_label: str
    answer_value: str
    source: str
    is_sensitive: bool
    needs_user_input: bool


class ApplicationLogResponse(BaseModel):
    id: uuid.UUID
    stage: str
    level: str
    message: str
    created_at: datetime


class ApplicationSummaryResponse(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    company_name: str
    job_title: str
    source_name: str
    origin_platform: str
    original_url: str
    match_score: float | None
    posted_at_ist: datetime | None
    resume_version: str
    status: str
    application_method: str
    eligibility_passed: bool
    blocker_reason: str
    confirmation_ref: str
    submitted_at: datetime | None
    updated_at: datetime


class ApplicationDetailResponse(BaseModel):
    summary: ApplicationSummaryResponse
    eligibility_reasons: list[str]
    mapped_fields: dict[str, Any]
    tailored_resume: TailoredDocumentResponse | None
    cover_letter: TailoredDocumentResponse | None
    answers: list[ApplicationAnswerResponse]
    logs: list[ApplicationLogResponse]


class BatchPrepareResponse(BaseModel):
    prepared_count: int
    skipped_cap: int
    applications: list[ApplicationSummaryResponse]


class AutoApplyStatusResponse(BaseModel):
    auto_apply_enabled: bool
    submitted_today: int
    daily_limit: int
    remaining_today: int


class AutoApplyToggleRequest(BaseModel):
    enabled: bool


class BatchAutoApplyResponse(BaseModel):
    processed_count: int
    submitted_or_confirmed: int
    manual_action_required: int
    failed: int
    applications: list[ApplicationSummaryResponse]


class MarkManualSubmittedRequest(BaseModel):
    confirmation_ref: str = Field(default="MANUAL-SUBMITTED", max_length=255)
    notes: str = Field(default="", max_length=1000)


class UpdateApplicationStatusRequest(BaseModel):
    status: VALID_APPLICATION_STATUS
    confirmation_ref: str = Field(default="", max_length=255)
    notes: str = Field(default="", max_length=1000)


class ApplicationHistoryItemResponse(BaseModel):
    id: uuid.UUID
    application_id: uuid.UUID
    company_name: str
    job_title: str
    application_status: str
    stage: str
    level: str
    message: str
    created_at: datetime
