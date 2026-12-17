"""Candidate Vault ORM models: profiles, resumes, and extracted skills."""

from datetime import datetime
from typing import Any
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CandidateProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Single-user Candidate Vault storing verified personal and application data."""

    __tablename__ = "candidate_profiles"

    full_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(254), default="", nullable=False)
    phone: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    location: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    years_of_experience: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    headline: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)

    linkedin_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    github_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    portfolio_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)

    default_cover_letter: Mapped[str] = mapped_column(Text, default="", nullable=False)
    work_authorization: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    notice_period: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    expected_salary_text: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    willing_to_relocate: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    education_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    experience_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    projects_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    common_answers_json: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)

    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    resumes: Mapped[list["Resume"]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="Resume.created_at.desc()",
    )
    skills: Mapped[list["CandidateSkill"]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="CandidateSkill.skill_name.asc()",
    )


class Resume(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Uploaded PDF resume versions with extracted text and storage pointer."""

    __tablename__ = "resumes"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_label: Mapped[str] = mapped_column(String(120), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    parsed_data_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="resumes")


class CandidateSkill(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Normalized skill inventory belonging to the candidate profile."""

    __tablename__ = "candidate_skills"

    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name: Mapped[str] = mapped_column(String(100), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), default="technical", nullable=False)
    years_used: Mapped[float | None] = mapped_column(Float, nullable=True)
    proficiency: Mapped[str] = mapped_column(String(40), default="", nullable=False)

    profile: Mapped["CandidateProfile"] = relationship(back_populates="skills")
