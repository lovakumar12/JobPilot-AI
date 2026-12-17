"""Export ORM models so Alembic autogenerate discovers all tables."""

from app.models.applications import (
    Application,
    ApplicationAnswer,
    ApplicationLog,
    TailoredDocument,
)
from app.models.base import Base
from app.models.candidate import CandidateProfile, CandidateSkill, Resume
from app.models.jobs import JobListing, JobMatch, JobPreference, JobSearchRun, JobSource
from app.models.system import ApiUsage, SystemSetting

__all__ = [
    "ApiUsage",
    "Application",
    "ApplicationAnswer",
    "ApplicationLog",
    "Base",
    "CandidateProfile",
    "CandidateSkill",
    "JobListing",
    "JobMatch",
    "JobPreference",
    "JobSearchRun",
    "JobSource",
    "Resume",
    "SystemSetting",
    "TailoredDocument",
]
