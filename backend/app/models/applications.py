"""Application intelligence and tracking ORM models."""

from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TailoredDocument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Job-specific factual resume version or tailored cover letter."""

    __tablename__ = "tailored_documents"

    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("job_listings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    base_resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
    )
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    storage_backend: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    content_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    structured_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    llm_generated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Application(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tracks the full lifecycle of a single job application."""

    __tablename__ = "applications"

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
    resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
    )
    tailored_resume_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tailored_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    cover_letter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tailored_documents.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(String(40), default="PREPARED", nullable=False, index=True)
    application_method: Mapped[str] = mapped_column(String(32), default="manual_only", nullable=False)
    eligibility_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    eligibility_reasons_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    mapped_fields_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    blocker_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confirmation_ref: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    answers: Mapped[list["ApplicationAnswer"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationAnswer.created_at.asc()",
    )
    logs: Mapped[list["ApplicationLog"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationLog.created_at.desc()",
    )


class ApplicationAnswer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Mapped form fields and non-sensitive/missing question answers per application."""

    __tablename__ = "application_answers"

    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_name: Mapped[str] = mapped_column(String(120), nullable=False)
    question_label: Mapped[str] = mapped_column(String(500), nullable=False)
    answer_value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="candidate_vault", nullable=False)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_user_input: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    application: Mapped["Application"] = relationship(back_populates="answers")


class ApplicationLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Immutable audit log of preparation, eligibility, submission, and error events."""

    __tablename__ = "application_logs"

    application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="info", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    application: Mapped["Application"] = relationship(back_populates="logs")
