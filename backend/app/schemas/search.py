"""Pydantic schemas for job preferences, discovery runs, estimates, and listings."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, Field


class JobSearchPreferencesPayload(BaseModel):
    """User-configurable job search criteria."""

    name: str = Field(default="Default Search", max_length=120)
    titles: list[str] = Field(
        default_factory=lambda: [
            "AI Engineer",
            "ML Engineer",
            "GenAI Engineer",
            "LLM Engineer",
            "Python AI Engineer",
        ],
        min_length=1,
    )
    min_experience: float = Field(default=0.0, ge=0.0, le=50.0)
    max_experience: float = Field(default=5.0, ge=0.0, le=50.0)
    locations: list[str] = Field(
        default_factory=lambda: ["Hyderabad", "Bengaluru", "Chennai", "Pune", "Mumbai", "India", "Remote"]
    )
    date_filter: Literal["today", "yesterday", "last_3_days", "custom"] = "last_3_days"
    custom_days: int | None = Field(default=None, ge=1, le=30)
    employment_types: list[str] = Field(default_factory=lambda: ["Full-time"])
    min_salary: int | None = Field(default=None, ge=0)
    target_count: Literal[50, 100] = 50
    greenhouse_boards: list[str] = Field(default_factory=list)
    lever_companies: list[str] = Field(default_factory=list)
    include_mock: bool = True
    include_unverified_dates: bool = True
    force_refresh: bool = False
    run_sync: bool = False


class JobPreferenceResponse(BaseModel):
    """Saved search preferences returned to frontend."""

    id: uuid.UUID
    name: str
    titles: list[str]
    min_experience: float
    max_experience: float
    locations: list[str]
    date_filter: str
    custom_days: int | None
    employment_types: list[str]
    min_salary: int | None
    target_count: int


class SourceStatusResponse(BaseModel):
    """Discovery adapter availability summary."""

    source_key: str
    display_name: str
    source_type: str
    configured: bool
    supports_auto_apply: bool
    estimated_cost_per_request_usd: float


class SearchEstimateSourceBreakdown(BaseModel):
    source_key: str
    display_name: str
    source_type: str
    estimated_requests: int
    estimated_cost_usd: float


class SearchEstimateResponse(BaseModel):
    """Pre-run cost and title variation estimate."""

    title_variations: list[str]
    estimated_requests: int
    estimated_cost_usd: float
    sources: list[SearchEstimateSourceBreakdown]


class JobSearchRunResponse(BaseModel):
    """Live progress and summary of a discovery run."""

    id: uuid.UUID
    status: str
    title_variations_json: list[str]
    sources_queried_json: list[str]
    total_fetched: int
    total_deduplicated: int
    total_verified_fresh: int
    total_saved: int
    estimated_cost_usd: float
    actual_cost_usd: float
    progress_pct: int
    current_step: str
    error_message: str
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class JobListingResponse(BaseModel):
    """Normalized discovered job listing."""

    id: uuid.UUID
    external_job_id: str
    source_name: str
    origin_platform: str
    company_name: str
    title: str
    location: str
    employment_type: str
    experience_req: str
    min_exp_years: float | None
    max_exp_years: float | None
    description: str
    salary_text: str
    posted_at_ist: datetime | None
    discovered_at: datetime
    original_url: str
    canonical_url: str
    application_method: str
    date_verification_status: str
    is_expired: bool
    is_mock: bool
