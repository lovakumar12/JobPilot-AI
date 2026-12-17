"""Job discovery ORM models: preferences, sources, listings, and search runs."""

from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class JobPreference(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Saved user job search configuration."""

    __tablename__ = "job_preferences"

    name: Mapped[str] = mapped_column(String(120), default="Default Search", nullable=False)
    titles_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    min_experience: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_experience: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    locations_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    date_filter: Mapped[str] = mapped_column(String(32), default="last_3_days", nullable=False)
    custom_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    employment_types_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    min_salary: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_count: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)


class JobSource(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Registered job discovery adapter metadata and runtime enablement."""

    __tablename__ = "job_sources"

    source_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    supports_auto_apply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class JobListing(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Normalized, deduplicated job listing discovered across sources."""

    __tablename__ = "job_listings"

    external_job_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    origin_platform: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    experience_req: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    min_exp_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_exp_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    salary_text: Mapped[str] = mapped_column(String(160), default="", nullable=False)

    posted_at_ist: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    updated_at_ist: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    original_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(1000), nullable=False, index=True)
    dedup_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    application_method: Mapped[str] = mapped_column(String(32), default="manual_only", nullable=False)
    date_verification_status: Mapped[str] = mapped_column(
        String(32), default="DATE_UNVERIFIED", nullable=False, index=True
    )
    is_expired: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    raw_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class JobMatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Resume-to-job compatibility evaluation produced by Agent B."""

    __tablename__ = "job_matches"

    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("job_listings.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hard_filter_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    hard_filter_reasons_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    skills_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    experience_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    responsibilities_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    projects_domain_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    preferences_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), default="Excluded", nullable=False, index=True)

    matched_skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    llm_enriched: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class JobSearchRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Execution record and live progress for a Job Discovery run."""

    __tablename__ = "job_search_runs"

    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False, index=True)
    preferences_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    title_variations_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    sources_queried_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    query_cache_key: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)

    total_fetched: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_deduplicated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_verified_fresh: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_saved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    actual_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_step: Mapped[str] = mapped_column(String(160), default="Queued", nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
