"""Security posture inspection, audit events, and non-secret database backup export."""

from datetime import UTC, datetime
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user_email, get_db_session
from app.core.config import Settings
from app.models.applications import Application, ApplicationLog
from app.models.candidate import CandidateProfile
from app.models.jobs import JobPreference
from app.models.system import SystemSetting
from app.schemas.system import SecurityPostureResponse
from app.services.storage import restore_snapshot_from_mongo, sync_snapshot_to_mongo

router = APIRouter(prefix="/security", tags=["security"])


@router.get("/status", response_model=SecurityPostureResponse)
def get_security_posture(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SecurityPostureResponse:
    """Return security configuration flags and recent audit events (never exposing secrets)."""
    logs = db.scalars(
        select(ApplicationLog).order_by(ApplicationLog.created_at.desc()).limit(20)
    ).all()

    return SecurityPostureResponse(
        app_env=settings.app_env,
        single_user_email=settings.admin_email,
        password_hashing="Argon2id",
        storage_backend=settings.storage_backend,
        s3_bucket_configured=bool(settings.aws_s3_bucket),
        mongodb_configured=bool(settings.mongodb_uri),
        llm_provider=settings.llm_provider,
        llm_key_configured=bool(
            (settings.llm_provider == "groq" and settings.groq_api_key)
            or (settings.llm_provider == "gemini" and settings.gemini_api_key)
            or (settings.llm_provider == "bedrock" and bool(settings.aws_access_key_id))
        ),
        serper_configured=bool(settings.serper_api_key),
        serpapi_configured=bool(settings.serpapi_api_key),
        remotive_enabled=settings.enable_remotive_source,
        arbeitnow_enabled=settings.enable_arbeitnow_source,
        remoteok_enabled=settings.enable_remoteok_source,
        jobicy_enabled=settings.enable_jobicy_source,
        himalayas_enabled=settings.enable_himalayas_source,
        themuse_enabled=settings.enable_themuse_source,
        jsearch_configured=bool(settings.jsearch_api_key),
        adzuna_configured=bool(settings.adzuna_app_id and settings.adzuna_api_key),
        greenhouse_key_configured=bool(settings.greenhouse_api_key),
        lever_key_configured=bool(settings.lever_api_key),
        auth_rate_limit_attempts=settings.auth_rate_limit_attempts,
        auth_rate_limit_window_seconds=settings.auth_rate_limit_window_seconds,
        cors_origins=settings.cors_origins_list,
        recent_audit_events=[
            {
                "id": str(log.id),
                "stage": log.stage,
                "level": log.level,
                "message": log.message,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
    )


@router.get("/backup")
def download_workspace_backup(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Export a non-secret JSON backup of Candidate Vault, preferences, settings, and applications."""
    profile = db.scalar(select(CandidateProfile).limit(1))
    prefs = db.scalars(select(JobPreference)).all()
    apps = db.scalars(select(Application)).all()
    sys_setting = db.scalar(select(SystemSetting).limit(1))

    snapshot = {
        "exported_at_utc": datetime.now(UTC).isoformat(),
        "candidate_profile": (
            {
                "full_name": profile.full_name,
                "email": profile.email,
                "location": profile.location,
                "years_of_experience": profile.years_of_experience,
                "headline": profile.headline,
                "work_authorization": profile.work_authorization,
                "notice_period": profile.notice_period,
                "is_verified": profile.is_verified,
            }
            if profile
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
                "target_count": p.target_count,
            }
            for p in prefs
        ],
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
        "system_settings": (
            {
                "auto_apply_enabled": sys_setting.auto_apply_enabled,
                "emergency_cost_stop": sys_setting.emergency_cost_stop,
                "daily_application_limit": sys_setting.daily_application_limit,
                "daily_api_budget_usd": sys_setting.daily_api_budget_usd,
                "monthly_api_budget_usd": sys_setting.monthly_api_budget_usd,
            }
            if sys_setting
            else None
        ),
    }

    content = json.dumps(snapshot, indent=2).encode("utf-8")
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="jobpilot_backup.json"'},
    )


@router.post("/mongo-backup")
def sync_workspace_to_mongodb(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    """Sync Candidate Vault, resume PDFs, preferences, and application history to MongoDB Atlas."""
    if not settings.mongodb_uri:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MONGODB_URI is not configured.",
        )
    try:
        return sync_snapshot_to_mongo(db, settings)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"MongoDB Atlas sync failed: {exc}",
        ) from exc


@router.post("/mongo-restore")
def restore_workspace_from_mongodb(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> dict[str, object]:
    """Restore Candidate Vault, resume PDFs, and preferences from MongoDB Atlas when DB is empty."""
    if not settings.mongodb_uri:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="MONGODB_URI is not configured.",
        )
    try:
        return restore_snapshot_from_mongo(db, settings)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"MongoDB Atlas restore failed: {exc}",
        ) from exc
