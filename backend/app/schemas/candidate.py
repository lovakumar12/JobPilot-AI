"""Pydantic schemas for Candidate Vault, skills, and resume versions."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, Field


class SkillItemSchema(BaseModel):
    """Skill entry inside the Candidate Vault."""

    skill_name: str = Field(min_length=1, max_length=100)
    category: str = Field(default="technical", max_length=64)
    years_used: float | None = Field(default=None, ge=0.0, le=50.0)
    proficiency: str = Field(default="", max_length=40)


class CandidateProfileUpdate(BaseModel):
    """Editable Candidate Vault payload verified by the user."""

    full_name: str = Field(default="", max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=40)
    location: str = Field(default="", max_length=160)
    years_of_experience: float = Field(default=0.0, ge=0.0, le=60.0)
    headline: str = Field(default="", max_length=240)
    summary: str = Field(default="", max_length=5000)

    linkedin_url: str = Field(default="", max_length=500)
    github_url: str = Field(default="", max_length=500)
    portfolio_url: str = Field(default="", max_length=500)

    default_cover_letter: str = Field(default="", max_length=10000)
    work_authorization: str = Field(default="", max_length=160)
    notice_period: str = Field(default="", max_length=80)
    expected_salary_text: str = Field(default="", max_length=120)
    willing_to_relocate: bool | None = None

    education_json: list[dict[str, Any]] = Field(default_factory=list)
    experience_json: list[dict[str, Any]] = Field(default_factory=list)
    projects_json: list[dict[str, Any]] = Field(default_factory=list)
    common_answers_json: dict[str, str] = Field(default_factory=dict)

    skills: list[SkillItemSchema] = Field(default_factory=list)
    is_verified: bool = True


class CandidateSkillResponse(BaseModel):
    """Serialized skill row."""

    id: uuid.UUID
    skill_name: str
    normalized_name: str
    category: str
    years_used: float | None
    proficiency: str


class ResumeResponse(BaseModel):
    """Serialized resume version metadata and extracted text preview."""

    id: uuid.UUID
    version_label: str
    original_filename: str
    storage_backend: str
    file_size_bytes: int
    sha256_checksum: str
    extracted_text: str
    parsed_data_json: dict[str, Any]
    is_active: bool
    is_verified: bool
    created_at: datetime


class CandidateProfileResponse(BaseModel):
    """Serialized Candidate Vault profile."""

    id: uuid.UUID
    full_name: str
    email: str
    phone: str
    location: str
    years_of_experience: float
    headline: str
    summary: str
    linkedin_url: str
    github_url: str
    portfolio_url: str
    default_cover_letter: str
    work_authorization: str
    notice_period: str
    expected_salary_text: str
    willing_to_relocate: bool | None
    education_json: list[dict[str, Any]]
    experience_json: list[dict[str, Any]]
    projects_json: list[dict[str, Any]]
    common_answers_json: dict[str, str]
    is_verified: bool
    verified_at: datetime | None
    updated_at: datetime


class CandidateVaultResponse(BaseModel):
    """Combined Candidate Vault response with profile, skills, and resume versions."""

    profile: CandidateProfileResponse | None
    skills: list[CandidateSkillResponse]
    resumes: list[ResumeResponse]


class SignedUrlResponse(BaseModel):
    """Short-lived signed preview URL for a resume PDF."""

    url: str
    expires_in: int
