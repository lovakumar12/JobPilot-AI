"""MongoDB Atlas cloud backup and restore service for persisting Vault & state across free hosting restarts."""

import base64
from datetime import UTC, datetime
import logging
from typing import Any
import uuid

from pymongo import MongoClient
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.models.applications import Application
from app.models.candidate import CandidateProfile, CandidateSkill, Resume
from app.models.jobs import JobPreference
from app.models.system import SystemSetting
from app.services.storage.provider import StorageProvider, get_storage_provider

logger = logging.getLogger(__name__)

_MAX_INLINE_RESUME_BYTES = 6_000_000
_BACKUP_DOC_ID = "latest_workspace"
_COLLECTION_NAME = "workspace_backups"


def _get_mongo_client(settings: Settings) -> MongoClient:
    if not settings.mongodb_uri:
        raise ValueError("MONGODB_URI is not configured.")
    return MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=8000)


def build_workspace_snapshot(db: Session, storage: StorageProvider | None = None) -> dict[str, Any]:
    """Serialize Candidate Vault, resumes, preferences, settings, and application refs."""
    profile = db.scalar(
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
        .limit(1)
    )
    prefs = list(db.scalars(select(JobPreference)).all())
    sys_setting = db.scalar(select(SystemSetting).limit(1))
    apps = list(db.scalars(select(Application)).all())

    resumes_data: list[dict[str, Any]] = []
    if profile is not None:
        for res in profile.resumes:
            pdf_b64 = ""
            if storage is not None and res.file_size_bytes <= _MAX_INLINE_RESUME_BYTES:
                try:
                    raw_bytes = storage.read_bytes(res.storage_key)
                    pdf_b64 = base64.b64encode(raw_bytes).decode("ascii")
                except Exception:
                    pdf_b64 = ""
            resumes_data.append(
                {
                    "id": str(res.id),
                    "version_label": res.version_label,
                    "original_filename": res.original_filename,
                    "storage_key": res.storage_key,
                    "file_size_bytes": res.file_size_bytes,
                    "sha256_checksum": res.sha256_checksum,
                    "extracted_text": res.extracted_text,
                    "parsed_data_json": res.parsed_data_json,
                    "is_active": res.is_active,
                    "is_verified": res.is_verified,
                    "pdf_base64": pdf_b64,
                }
            )

    return {
        "_id": _BACKUP_DOC_ID,
        "synced_at_utc": datetime.now(UTC).isoformat(),
        "candidate_profile": (
            {
                "full_name": profile.full_name,
                "email": profile.email,
                "phone": profile.phone,
                "location": profile.location,
                "years_of_experience": profile.years_of_experience,
                "headline": profile.headline,
                "summary": profile.summary,
                "linkedin_url": profile.linkedin_url,
                "github_url": profile.github_url,
                "portfolio_url": profile.portfolio_url,
                "default_cover_letter": profile.default_cover_letter,
                "work_authorization": profile.work_authorization,
                "notice_period": profile.notice_period,
                "expected_salary_text": profile.expected_salary_text,
                "willing_to_relocate": profile.willing_to_relocate,
                "education_json": profile.education_json,
                "experience_json": profile.experience_json,
                "projects_json": profile.projects_json,
                "common_answers_json": profile.common_answers_json,
                "is_verified": profile.is_verified,
                "skills": [
                    {
                        "skill_name": s.skill_name,
                        "normalized_name": s.normalized_name,
                        "category": s.category,
                        "years_used": s.years_used,
                        "proficiency": s.proficiency,
                    }
                    for s in profile.skills
                ],
                "resumes": resumes_data,
            }
            if profile is not None
            else None
        ),
        "job_preferences": [
            {
                "name": p.name,
                "titles": p.titles_json,
                "min_experience": p.min_experience,
                "max_experience": p.max_experience,
                "locations": p.locations_json,
                "date_filter": p.date_filter,
                "custom_days": p.custom_days,
                "employment_types": p.employment_types_json,
                "min_salary": p.min_salary,
                "target_count": p.target_count,
                "is_default": p.is_default,
            }
            for p in prefs
        ],
        "system_settings": (
            {
                "auto_apply_enabled": sys_setting.auto_apply_enabled,
                "emergency_cost_stop": sys_setting.emergency_cost_stop,
                "max_results_per_search": sys_setting.max_results_per_search,
                "max_ai_evals_per_search": sys_setting.max_ai_evals_per_search,
                "max_tailored_resumes_per_search": sys_setting.max_tailored_resumes_per_search,
                "daily_application_limit": sys_setting.daily_application_limit,
                "daily_api_budget_usd": sys_setting.daily_api_budget_usd,
                "monthly_api_budget_usd": sys_setting.monthly_api_budget_usd,
                "weight_skills": sys_setting.weight_skills,
                "weight_experience": sys_setting.weight_experience,
                "weight_responsibilities": sys_setting.weight_responsibilities,
                "weight_projects_domain": sys_setting.weight_projects_domain,
                "weight_preferences": sys_setting.weight_preferences,
            }
            if sys_setting is not None
            else None
        ),
        "applications": [
            {
                "id": str(a.id),
                "job_id": str(a.job_id),
                "status": a.status,
                "application_method": a.application_method,
                "confirmation_ref": a.confirmation_ref,
                "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            }
            for a in apps
        ],
    }


def sync_snapshot_to_mongo(
    db: Session,
    settings: Settings,
    storage: StorageProvider | None = None,
    mongo_client: MongoClient | None = None,
) -> dict[str, Any]:
    """Upsert the workspace backup snapshot to MongoDB Atlas."""
    store = storage or get_storage_provider(settings)
    snapshot = build_workspace_snapshot(db, storage=store)

    client = mongo_client or _get_mongo_client(settings)
    close_after = mongo_client is None
    try:
        coll = client[settings.mongodb_db_name][_COLLECTION_NAME]
        coll.replace_one({"_id": _BACKUP_DOC_ID}, snapshot, upsert=True)
    finally:
        if close_after:
            client.close()

    prof = snapshot.get("candidate_profile") or {}
    return {
        "synced_at_utc": snapshot["synced_at_utc"],
        "database": settings.mongodb_db_name,
        "collection": _COLLECTION_NAME,
        "has_candidate_vault": snapshot.get("candidate_profile") is not None,
        "resumes_count": len(prof.get("resumes") or []),
        "applications_count": len(snapshot.get("applications") or []),
    }


def restore_snapshot_from_mongo(
    db: Session,
    settings: Settings,
    storage: StorageProvider | None = None,
    mongo_client: MongoClient | None = None,
) -> dict[str, Any]:
    """Restore Candidate Vault, resumes, preferences, and settings from MongoDB Atlas."""
    client = mongo_client or _get_mongo_client(settings)
    close_after = mongo_client is None
    try:
        coll = client[settings.mongodb_db_name][_COLLECTION_NAME]
        snapshot = coll.find_one({"_id": _BACKUP_DOC_ID})
    finally:
        if close_after:
            client.close()

    if not snapshot:
        return {"restored": False, "reason": "No MongoDB Atlas backup snapshot found yet."}

    store = storage or get_storage_provider(settings)
    restored_resumes = 0

    prof_data = snapshot.get("candidate_profile")
    if prof_data and db.scalar(select(CandidateProfile).limit(1)) is None:
        profile = CandidateProfile(
            full_name=prof_data.get("full_name", ""),
            email=prof_data.get("email", ""),
            phone=prof_data.get("phone", ""),
            location=prof_data.get("location", ""),
            years_of_experience=float(prof_data.get("years_of_experience") or 0.0),
            headline=prof_data.get("headline", ""),
            summary=prof_data.get("summary", ""),
            linkedin_url=prof_data.get("linkedin_url", ""),
            github_url=prof_data.get("github_url", ""),
            portfolio_url=prof_data.get("portfolio_url", ""),
            default_cover_letter=prof_data.get("default_cover_letter", ""),
            work_authorization=prof_data.get("work_authorization", ""),
            notice_period=prof_data.get("notice_period", ""),
            expected_salary_text=prof_data.get("expected_salary_text", ""),
            willing_to_relocate=prof_data.get("willing_to_relocate"),
            education_json=prof_data.get("education_json") or [],
            experience_json=prof_data.get("experience_json") or [],
            projects_json=prof_data.get("projects_json") or [],
            common_answers_json=prof_data.get("common_answers_json") or {},
            is_verified=bool(prof_data.get("is_verified", False)),
            verified_at=datetime.now(UTC) if prof_data.get("is_verified") else None,
        )
        db.add(profile)
        db.flush()

        for sk in prof_data.get("skills") or []:
            db.add(
                CandidateSkill(
                    profile_id=profile.id,
                    skill_name=sk.get("skill_name", ""),
                    normalized_name=sk.get("normalized_name", ""),
                    category=sk.get("category", "technical"),
                    years_used=sk.get("years_used"),
                    proficiency=sk.get("proficiency", ""),
                )
            )

        for res in prof_data.get("resumes") or []:
            pdf_b64 = res.get("pdf_base64") or ""
            storage_key = res.get("storage_key") or f"resumes/{uuid.uuid4().hex}.pdf"
            if pdf_b64:
                store.save_bytes(
                    storage_key,
                    base64.b64decode(pdf_b64),
                    content_type="application/pdf",
                )
            db.add(
                Resume(
                    profile_id=profile.id,
                    version_label=res.get("version_label", "v1"),
                    original_filename=res.get("original_filename", "resume.pdf"),
                    storage_backend=store.backend_name,
                    storage_key=storage_key,
                    file_size_bytes=int(res.get("file_size_bytes") or 0),
                    sha256_checksum=res.get("sha256_checksum", ""),
                    extracted_text=res.get("extracted_text", ""),
                    parsed_data_json=res.get("parsed_data_json") or {},
                    is_active=bool(res.get("is_active", True)),
                    is_verified=bool(res.get("is_verified", False)),
                )
            )
            restored_resumes += 1

    if db.scalar(select(JobPreference).limit(1)) is None:
        for pref in snapshot.get("job_preferences") or []:
            db.add(
                JobPreference(
                    name=pref.get("name", "Default Search"),
                    titles_json=pref.get("titles") or [],
                    min_experience=float(pref.get("min_experience") or 0.0),
                    max_experience=float(pref.get("max_experience") or 5.0),
                    locations_json=pref.get("locations") or [],
                    date_filter=pref.get("date_filter", "last_3_days"),
                    custom_days=pref.get("custom_days"),
                    employment_types_json=pref.get("employment_types") or ["Full-time"],
                    min_salary=pref.get("min_salary"),
                    target_count=int(pref.get("target_count") or 50),
                    is_default=bool(pref.get("is_default", True)),
                )
            )

    sys_data = snapshot.get("system_settings")
    if sys_data and db.scalar(select(SystemSetting).limit(1)) is None:
        db.add(SystemSetting(setting_key="default", **sys_data))

    db.commit()
    return {
        "restored": True,
        "synced_at_utc": snapshot.get("synced_at_utc"),
        "restored_resumes": restored_resumes,
    }


def auto_sync_to_mongo_safe(db: Session, settings: Settings) -> None:
    """Best-effort background-safe sync to MongoDB Atlas when MONGODB_URI is set."""
    if not settings.mongodb_uri or settings.app_env == "test":
        return
    try:
        sync_snapshot_to_mongo(db, settings)
    except Exception as exc:
        logger.warning("MongoDB Atlas auto-sync skipped: %s", exc)
