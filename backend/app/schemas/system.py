"""Pydantic schemas for system settings, API cost usage, and security posture."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, Field, model_validator


class SystemSettingsPayload(BaseModel):
    """Editable runtime safety caps, budgets, switches, and matching weights."""

    auto_apply_enabled: bool = False
    emergency_cost_stop: bool = False
    max_results_per_search: int = Field(default=100, ge=1, le=200)
    max_ai_evals_per_search: int = Field(default=20, ge=0, le=100)
    max_tailored_resumes_per_search: int = Field(default=10, ge=0, le=50)
    daily_application_limit: int = Field(default=10, ge=0, le=100)
    daily_api_budget_usd: float = Field(default=1.50, ge=0.0, le=1000.0)
    monthly_api_budget_usd: float = Field(default=10.00, ge=0.0, le=10000.0)
    weight_skills: float = Field(default=0.30, ge=0.0, le=1.0)
    weight_experience: float = Field(default=0.25, ge=0.0, le=1.0)
    weight_responsibilities: float = Field(default=0.20, ge=0.0, le=1.0)
    weight_projects_domain: float = Field(default=0.15, ge=0.0, le=1.0)
    weight_preferences: float = Field(default=0.10, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_weights_sum(self) -> "SystemSettingsPayload":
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


class ProviderUsageBreakdown(BaseModel):
    provider: str
    requests: int
    estimated_cost_usd: float


class ApiUsageRecordResponse(BaseModel):
    id: uuid.UUID
    provider: str
    operation: str
    request_count: int
    estimated_cost_usd: float
    created_at: datetime


class ApiUsageSummaryResponse(BaseModel):
    daily_spend_usd: float
    daily_budget_usd: float
    monthly_spend_usd: float
    monthly_budget_usd: float
    emergency_cost_stop: bool
    by_provider: list[ProviderUsageBreakdown]
    recent_events: list[ApiUsageRecordResponse]


class SecurityPostureResponse(BaseModel):
    app_env: str
    single_user_email: str
    password_hashing: str
    storage_backend: str
    s3_bucket_configured: bool
    mongodb_configured: bool = False
    llm_provider: str
    llm_key_configured: bool
    serper_configured: bool
    serpapi_configured: bool
    remotive_enabled: bool
    arbeitnow_enabled: bool
    remoteok_enabled: bool = True
    jobicy_enabled: bool = True
    himalayas_enabled: bool = True
    themuse_enabled: bool
    jsearch_configured: bool
    adzuna_configured: bool
    greenhouse_key_configured: bool
    lever_key_configured: bool
    auth_rate_limit_attempts: int
    auth_rate_limit_window_seconds: int
    cors_origins: list[str]
    recent_audit_events: list[dict[str, Any]]


class DashboardMetricsResponse(BaseModel):
    jobs_discovered_today: int
    verified_fresh_jobs: int
    strong_matches: int
    applications_submitted: int
    applications_confirmed: int
    failed_applications: int
    manual_actions_required: int
    api_expenditure_today_usd: float
    api_expenditure_month_usd: float
