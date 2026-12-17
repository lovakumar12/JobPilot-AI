"""Phase 5: tailored_documents, applications, application_answers, application_logs.

Revision ID: 0005_phase5_application_intelligence
Revises: 0004_phase4_job_matching
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0005_phase5_app_intel"
down_revision: str | Sequence[str] | None = "0004_phase4_job_matching"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tailored_documents",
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
        sa.Column(
            "base_resume_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("resumes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("doc_type", sa.String(length=32), nullable=False),
        sa.Column("storage_backend", sa.String(length=32), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("structured_json", sa.JSON(), nullable=False),
        sa.Column("llm_generated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_tailored_documents_job_id", "tailored_documents", ["job_id"])
    op.create_index("ix_tailored_documents_profile_id", "tailored_documents", ["profile_id"])
    op.create_index("ix_tailored_documents_doc_type", "tailored_documents", ["doc_type"])
    op.create_index("ix_tailored_documents_storage_key", "tailored_documents", ["storage_key"], unique=True)

    op.create_table(
        "applications",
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
        sa.Column(
            "resume_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("resumes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "tailored_resume_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tailored_documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "cover_letter_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("tailored_documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="PREPARED"),
        sa.Column("application_method", sa.String(length=32), nullable=False, server_default="manual_only"),
        sa.Column("eligibility_passed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("eligibility_reasons_json", sa.JSON(), nullable=False),
        sa.Column("mapped_fields_json", sa.JSON(), nullable=False),
        sa.Column("blocker_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("confirmation_ref", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("dedup_key", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_applications_job_id", "applications", ["job_id"], unique=True)
    op.create_index("ix_applications_profile_id", "applications", ["profile_id"])
    op.create_index("ix_applications_status", "applications", ["status"])
    op.create_index("ix_applications_dedup_key", "applications", ["dedup_key"])
    op.create_index("ix_applications_submitted_at", "applications", ["submitted_at"])

    op.create_table(
        "application_answers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "application_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("field_name", sa.String(length=120), nullable=False),
        sa.Column("question_label", sa.String(length=500), nullable=False),
        sa.Column("answer_value", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.String(length=40), nullable=False, server_default="candidate_vault"),
        sa.Column("is_sensitive", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("needs_user_input", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_application_answers_application_id", "application_answers", ["application_id"])

    op.create_table(
        "application_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "application_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False, server_default="info"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_application_logs_application_id", "application_logs", ["application_id"])


def downgrade() -> None:
    op.drop_index("ix_application_logs_application_id", table_name="application_logs")
    op.drop_table("application_logs")

    op.drop_index("ix_application_answers_application_id", table_name="application_answers")
    op.drop_table("application_answers")

    for idx in (
        "ix_applications_submitted_at",
        "ix_applications_dedup_key",
        "ix_applications_status",
        "ix_applications_profile_id",
        "ix_applications_job_id",
    ):
        op.drop_index(idx, table_name="applications")
    op.drop_table("applications")

    for idx in (
        "ix_tailored_documents_storage_key",
        "ix_tailored_documents_doc_type",
        "ix_tailored_documents_profile_id",
        "ix_tailored_documents_job_id",
    ):
        op.drop_index(idx, table_name="tailored_documents")
    op.drop_table("tailored_documents")
