"""Phase 2: candidate_profiles, resumes, and candidate_skills tables.

Revision ID: 0002_phase2_candidate_vault
Revises: 0001_phase1_foundation
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0002_phase2_candidate_vault"
down_revision: str | Sequence[str] | None = "0001_phase1_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "candidate_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=254), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("location", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("years_of_experience", sa.Float(), nullable=False, server_default="0"),
        sa.Column("headline", sa.String(length=240), nullable=False, server_default=""),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("linkedin_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("github_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("portfolio_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("default_cover_letter", sa.Text(), nullable=False, server_default=""),
        sa.Column("work_authorization", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("notice_period", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("expected_salary_text", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("willing_to_relocate", sa.Boolean(), nullable=True),
        sa.Column("education_json", sa.JSON(), nullable=False),
        sa.Column("experience_json", sa.JSON(), nullable=False),
        sa.Column("projects_json", sa.JSON(), nullable=False),
        sa.Column("common_answers_json", sa.JSON(), nullable=False),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "resumes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_label", sa.String(length=120), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_backend", sa.String(length=32), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("parsed_data_json", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_resumes_profile_id", "resumes", ["profile_id"])
    op.create_index("ix_resumes_storage_key", "resumes", ["storage_key"], unique=True)
    op.create_index("ix_resumes_sha256_checksum", "resumes", ["sha256_checksum"])
    op.create_index("ix_resumes_is_active", "resumes", ["is_active"])

    op.create_table(
        "candidate_skills",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "profile_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="technical"),
        sa.Column("years_used", sa.Float(), nullable=True),
        sa.Column("proficiency", sa.String(length=40), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_candidate_skills_profile_id", "candidate_skills", ["profile_id"])
    op.create_index("ix_candidate_skills_normalized_name", "candidate_skills", ["normalized_name"])


def downgrade() -> None:
    op.drop_index("ix_candidate_skills_normalized_name", table_name="candidate_skills")
    op.drop_index("ix_candidate_skills_profile_id", table_name="candidate_skills")
    op.drop_table("candidate_skills")

    op.drop_index("ix_resumes_is_active", table_name="resumes")
    op.drop_index("ix_resumes_sha256_checksum", table_name="resumes")
    op.drop_index("ix_resumes_storage_key", table_name="resumes")
    op.drop_index("ix_resumes_profile_id", table_name="resumes")
    op.drop_table("resumes")

    op.drop_table("candidate_profiles")
