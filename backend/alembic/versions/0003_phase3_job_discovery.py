"""Phase 3: job discovery tables and api_usage ledger.

Revision ID: 0003_phase3_job_discovery
Revises: 0002_phase2_candidate_vault
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0003_phase3_job_discovery"
down_revision: str | Sequence[str] | None = "0002_phase2_candidate_vault"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False, server_default="Default Search"),
        sa.Column("titles_json", sa.JSON(), nullable=False),
        sa.Column("min_experience", sa.Float(), nullable=False, server_default="0"),
        sa.Column("max_experience", sa.Float(), nullable=False, server_default="5"),
        sa.Column("locations_json", sa.JSON(), nullable=False),
        sa.Column("date_filter", sa.String(length=32), nullable=False, server_default="last_3_days"),
        sa.Column("custom_days", sa.Integer(), nullable=True),
        sa.Column("employment_types_json", sa.JSON(), nullable=False),
        sa.Column("min_salary", sa.Integer(), nullable=True),
        sa.Column("target_count", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_job_preferences_is_default", "job_preferences", ["is_default"])

    op.create_table(
        "job_sources",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("source_key", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("supports_auto_apply", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_job_sources_source_key", "job_sources", ["source_key"], unique=True)

    op.create_table(
        "job_listings",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("external_job_id", sa.String(length=255), nullable=False),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("origin_platform", sa.String(length=80), nullable=False),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("employment_type", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("experience_req", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("min_exp_years", sa.Float(), nullable=True),
        sa.Column("max_exp_years", sa.Float(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("salary_text", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("posted_at_ist", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at_ist", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("original_url", sa.String(length=1000), nullable=False),
        sa.Column("canonical_url", sa.String(length=1000), nullable=False),
        sa.Column("dedup_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("application_method", sa.String(length=32), nullable=False, server_default="manual_only"),
        sa.Column("date_verification_status", sa.String(length=32), nullable=False, server_default="DATE_UNVERIFIED"),
        sa.Column("is_expired", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("raw_payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_job_listings_external_job_id", "job_listings", ["external_job_id"])
    op.create_index("ix_job_listings_source_name", "job_listings", ["source_name"])
    op.create_index("ix_job_listings_origin_platform", "job_listings", ["origin_platform"])
    op.create_index("ix_job_listings_company_name", "job_listings", ["company_name"])
    op.create_index("ix_job_listings_title", "job_listings", ["title"])
    op.create_index("ix_job_listings_posted_at_ist", "job_listings", ["posted_at_ist"])
    op.create_index("ix_job_listings_canonical_url", "job_listings", ["canonical_url"])
    op.create_index("ix_job_listings_dedup_fingerprint", "job_listings", ["dedup_fingerprint"])
    op.create_index("ix_job_listings_date_verification_status", "job_listings", ["date_verification_status"])
    op.create_index("ix_job_listings_is_expired", "job_listings", ["is_expired"])
    op.create_index("ix_job_listings_is_mock", "job_listings", ["is_mock"])

    op.create_table(
        "job_search_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("preferences_json", sa.JSON(), nullable=False),
        sa.Column("title_variations_json", sa.JSON(), nullable=False),
        sa.Column("sources_queried_json", sa.JSON(), nullable=False),
        sa.Column("query_cache_key", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("total_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_deduplicated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_verified_fresh", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_saved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("actual_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("progress_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_step", sa.String(length=160), nullable=False, server_default="Queued"),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_job_search_runs_status", "job_search_runs", ["status"])
    op.create_index("ix_job_search_runs_query_cache_key", "job_search_runs", ["query_cache_key"])

    op.create_table(
        "api_usage",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_api_usage_provider", "api_usage", ["provider"])


def downgrade() -> None:
    op.drop_index("ix_api_usage_provider", table_name="api_usage")
    op.drop_table("api_usage")

    op.drop_index("ix_job_search_runs_query_cache_key", table_name="job_search_runs")
    op.drop_index("ix_job_search_runs_status", table_name="job_search_runs")
    op.drop_table("job_search_runs")

    for idx_name in (
        "ix_job_listings_is_mock",
        "ix_job_listings_is_expired",
        "ix_job_listings_date_verification_status",
        "ix_job_listings_dedup_fingerprint",
        "ix_job_listings_canonical_url",
        "ix_job_listings_posted_at_ist",
        "ix_job_listings_title",
        "ix_job_listings_company_name",
        "ix_job_listings_origin_platform",
        "ix_job_listings_source_name",
        "ix_job_listings_external_job_id",
    ):
        op.drop_index(idx_name, table_name="job_listings")
    op.drop_table("job_listings")

    op.drop_index("ix_job_sources_source_key", table_name="job_sources")
    op.drop_table("job_sources")

    op.drop_index("ix_job_preferences_is_default", table_name="job_preferences")
    op.drop_table("job_preferences")
