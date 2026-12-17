"""System-wide runtime settings and API usage metering ORM models."""

from typing import Any

from sqlalchemy import Boolean, Float, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SystemSetting(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Persistent runtime limits and kill switches for the single candidate."""

    __tablename__ = "system_settings"

    setting_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    auto_apply_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    emergency_cost_stop: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_results_per_search: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    max_ai_evals_per_search: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    max_tailored_resumes_per_search: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    daily_application_limit: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    daily_api_budget_usd: Mapped[float] = mapped_column(Float, default=1.50, nullable=False)
    monthly_api_budget_usd: Mapped[float] = mapped_column(Float, default=10.00, nullable=False)
    weight_skills: Mapped[float] = mapped_column(Float, default=0.30, nullable=False)
    weight_experience: Mapped[float] = mapped_column(Float, default=0.25, nullable=False)
    weight_responsibilities: Mapped[float] = mapped_column(Float, default=0.20, nullable=False)
    weight_projects_domain: Mapped[float] = mapped_column(Float, default=0.15, nullable=False)
    weight_preferences: Mapped[float] = mapped_column(Float, default=0.10, nullable=False)


class ApiUsage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """API call and cost ledger per provider for daily/monthly budget enforcement."""

    __tablename__ = "api_usage"

    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
