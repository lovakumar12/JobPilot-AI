"""Phase 4: job_matches table and configurable scoring weights on system_settings.

Revision ID: 0004_phase4_job_matching
Revises: 0003_phase3_job_discovery
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0004_phase4_job_matching"
down_revision: str | Sequence[str] | None = "0003_phase3_job_discovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "system_settings",
        sa.Column("weight_skills", sa.Float(), nullable=False, server_default="0.30"),
    )
    op.add_column(
        "system_settings",
        sa.Column("weight_experience", sa.Float(), nullable=False, server_default="0.25"),
    )
    op.add_column(
        "system_settings",
        sa.Column("weight_responsibilities", sa.Float(), nullable=False, server_default="0.20"),
    )
    op.add_column(
        "system_settings",
        sa.Column("weight_projects_domain", sa.Float(), nullable=False, server_default="0.15"),
    )
    op.add_column(
        "system_settings",
        sa.Column("weight_preferences", sa.Float(), nullable=False, server_default="0.10"),
    )

    op.create_table(
        "job_matches",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "job_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("job_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hard_filter_passed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("hard_filter_reasons_json", sa.JSON(), nullable=False),
        sa.Column("skills_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("experience_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("responsibilities_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("projects_domain_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("preferences_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("total_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("category", sa.String(length=32), nullable=False, server_default="Excluded"),
        sa.Column("matched_skills_json", sa.JSON(), nullable=False),
        sa.Column("missing_skills_json", sa.JSON(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("llm_enriched", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_job_matches_job_id", "job_matches", ["job_id"], unique=True)
    op.create_index("ix_job_matches_profile_id", "job_matches", ["profile_id"])
    op.create_index("ix_job_matches_hard_filter_passed", "job_matches", ["hard_filter_passed"])
    op.create_index("ix_job_matches_total_score", "job_matches", ["total_score"])
    op.create_index("ix_job_matches_category", "job_matches", ["category"])


def downgrade() -> None:
    for idx in (
        "ix_job_matches_category",
        "ix_job_matches_total_score",
        "ix_job_matches_hard_filter_passed",
        "ix_job_matches_profile_id",
        "ix_job_matches_job_id",
    ):
        op.drop_index(idx, table_name="job_matches")
    op.drop_table("job_matches")

    op.drop_column("system_settings", "weight_preferences")
    op.drop_column("system_settings", "weight_projects_domain")
    op.drop_column("system_settings", "weight_responsibilities")
    op.drop_column("system_settings", "weight_experience")
    op.drop_column("system_settings", "weight_skills")
