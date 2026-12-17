"""Pydantic schemas for weighted job matching, explanations, and configurable weights."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field, model_validator

from app.schemas.search import JobListingResponse


class MatchingWeightsPayload(BaseModel):
    """Configurable weighted scoring distribution (must sum to 1.0)."""

    weight_skills: float = Field(default=0.30, ge=0.0, le=1.0)
    weight_experience: float = Field(default=0.25, ge=0.0, le=1.0)
    weight_responsibilities: float = Field(default=0.20, ge=0.0, le=1.0)
    weight_projects_domain: float = Field(default=0.15, ge=0.0, le=1.0)
    weight_preferences: float = Field(default=0.10, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_sum_to_one(self) -> "MatchingWeightsPayload":
        total = (
            self.weight_skills
            + self.weight_experience
            + self.weight_responsibilities
            + self.weight_projects_domain
            + self.weight_preferences
        )
        if abs(total - 1.0) > 0.01:
            raise ValueError("Matching weights must sum to 1.0 (100%).")
        return self


class RunMatchingRequest(BaseModel):
    """Optional parameters when running compatibility scoring."""

    use_llm_enrichment: bool = False


class RunMatchingSummary(BaseModel):
    """Aggregate summary returned after Agent B finishes scoring."""

    evaluated_count: int
    excellent_count: int
    good_count: int
    possible_count: int
    excluded_count: int
    llm_calls_used: int


class JobMatchResponse(BaseModel):
    """Detailed compatibility breakdown for one job."""

    id: uuid.UUID
    job_id: uuid.UUID
    hard_filter_passed: bool
    hard_filter_reasons: list[str]
    skills_score: float
    experience_score: float
    responsibilities_score: float
    projects_domain_score: float
    preferences_score: float
    total_score: float
    category: str
    matched_skills: list[str]
    missing_skills: list[str]
    explanation: str
    llm_enriched: bool
    updated_at: datetime


class JobWithMatchResponse(BaseModel):
    """Combined job listing + optional match evaluation."""

    job: JobListingResponse
    match: JobMatchResponse | None
