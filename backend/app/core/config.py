"""Application configuration loaded from environment variables."""

from functools import lru_cache
import logging
import os
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings for JobPilot AI backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "JobPilot AI"
    app_version: str = "0.1.0"
    app_secret_key: str = Field(
        default="dev-only-secret-key-change-before-production-32chars",
        min_length=32,
    )
    access_token_expire_minutes: int = Field(default=720, ge=5, le=10080)

    admin_email: str = "candidate@example.com"
    admin_password_hash: str = ""

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/jobpilot"
    mongodb_uri: str = ""
    mongodb_db_name: str = "jobpilot_ai"

    # Storage (local dev or private AWS S3)
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_path: str = "./storage"
    aws_region: str = "ap-south-1"
    aws_s3_bucket: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    s3_signed_url_expire_seconds: int = Field(default=300, ge=30, le=3600)
    max_resume_upload_mb: int = Field(default=5, ge=1, le=20)

    # AI / LLM Provider (optional: mock | groq | bedrock | gemini)
    llm_provider: Literal["mock", "groq", "bedrock", "gemini"] = "mock"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    bedrock_model_id: str = "amazon.nova-micro-v1:0"
    bedrock_region: str = "us-east-1"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    # Job Discovery APIs (Free / No-CC friendly + optional paid)
    enable_mock_job_source: bool = True
    enable_remotive_source: bool = True
    enable_arbeitnow_source: bool = True
    enable_remoteok_source: bool = True
    enable_jobicy_source: bool = True
    enable_himalayas_source: bool = True
    enable_themuse_source: bool = False
    themuse_api_key: str = ""
    serper_api_key: str = ""
    jsearch_api_key: str = ""
    serpapi_api_key: str = ""
    adzuna_app_id: str = ""
    adzuna_api_key: str = ""
    adzuna_country: str = "in"
    greenhouse_board_tokens: str = ""
    lever_company_slugs: str = ""
    ashby_board_slugs: str = ""
    search_cache_ttl_minutes: int = Field(default=30, ge=0, le=1440)

    # Safety limits & cost controls
    auto_apply_enabled: bool = False
    playwright_autofill_enabled: bool = True
    playwright_headless: bool = True
    greenhouse_api_key: str = ""
    lever_api_key: str = ""
    enable_mock_ats_submit: bool = True
    max_results_per_search: int = Field(default=100, ge=1, le=200)
    max_ai_evals_per_search: int = Field(default=20, ge=0, le=100)
    max_tailored_resumes_per_search: int = Field(default=10, ge=0, le=50)
    daily_application_limit: int = Field(default=10, ge=0, le=100)
    daily_api_budget_usd: float = Field(default=1.50, ge=0.0)
    monthly_api_budget_usd: float = Field(default=10.00, ge=0.0)

    # Auth rate limiting
    auth_rate_limit_attempts: int = Field(default=10, ge=1, le=100)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

    @property
    def cors_origins_list(self) -> list[str]:
        """Return non-empty trimmed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        """Normalize Postgres driver schemes, fallback on unattached Render DB, and enforce prod secrets."""
        if (
            os.environ.get("RENDER")
            and "localhost:5432" in self.database_url
            and not os.environ.get("DATABASE_URL")
        ):
            logging.getLogger(__name__).warning(
                "RENDER detected without DATABASE_URL; falling back to sqlite:////tmp/jobpilot.db. "
                "Attach Render PostgreSQL or Supabase DATABASE_URL for persistent relational storage."
            )
            self.database_url = "sqlite:////tmp/jobpilot.db"

        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgres://") :]
        elif self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgresql://") :]

        if self.app_env == "production":
            if "change-before-production" in self.app_secret_key or "replace-with" in self.app_secret_key:
                raise ValueError("APP_SECRET_KEY must be set to a strong secret in production.")
            if not self.admin_password_hash:
                raise ValueError("ADMIN_PASSWORD_HASH must be configured in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
