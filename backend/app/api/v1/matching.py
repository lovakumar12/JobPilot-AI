"""Matching Engine API routes: run scoring, inspect breakdowns, configure weights."""

from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.matching_graph import run_matching_workflow
from app.api.deps import get_app_settings, get_current_user_email, get_db_session
from app.core.config import Settings
from app.models.jobs import JobListing, JobMatch
from app.models.system import SystemSetting
from app.schemas.matching import (
    JobMatchResponse,
    JobWithMatchResponse,
    MatchingWeightsPayload,
    RunMatchingRequest,
    RunMatchingSummary,
)
from app.schemas.search import JobListingResponse

router = APIRouter(prefix="/matching", tags=["matching"])


def _serialize_job(row: JobListing) -> JobListingResponse:
    return JobListingResponse(
        id=row.id,
        external_job_id=row.external_job_id,
        source_name=row.source_name,
        origin_platform=row.origin_platform,
        company_name=row.company_name,
        title=row.title,
        location=row.location,
        employment_type=row.employment_type,
        experience_req=row.experience_req,
        min_exp_years=row.min_exp_years,
        max_exp_years=row.max_exp_years,
        description=row.description,
        salary_text=row.salary_text,
        posted_at_ist=row.posted_at_ist,
        discovered_at=row.discovered_at,
        original_url=row.original_url,
        canonical_url=row.canonical_url,
        application_method=row.application_method,
        date_verification_status=row.date_verification_status,
        is_expired=row.is_expired,
        is_mock=row.is_mock,
    )


def _serialize_match(match: JobMatch) -> JobMatchResponse:
    return JobMatchResponse(
        id=match.id,
        job_id=match.job_id,
        hard_filter_passed=match.hard_filter_passed,
        hard_filter_reasons=match.hard_filter_reasons_json,
        skills_score=match.skills_score,
        experience_score=match.experience_score,
        responsibilities_score=match.responsibilities_score,
        projects_domain_score=match.projects_domain_score,
        preferences_score=match.preferences_score,
        total_score=match.total_score,
        category=match.category,
        matched_skills=match.matched_skills_json,
        missing_skills=match.missing_skills_json,
        explanation=match.explanation,
        llm_enriched=match.llm_enriched,
        updated_at=match.updated_at,
    )


@router.post("/run", response_model=RunMatchingSummary)
def run_matching(
    payload: RunMatchingRequest,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RunMatchingSummary:
    """Evaluate active jobs against the Candidate Vault using LangGraph Agent B."""
    try:
        summary = run_matching_workflow(
            db=db,
            settings=settings,
            use_llm_enrichment=payload.use_llm_enrichment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RunMatchingSummary(**summary)


@router.get("/results", response_model=list[JobWithMatchResponse])
def list_matched_jobs(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    category: str | None = Query(default=None),
    include_excluded: bool = Query(default=False),
    include_mock: bool = Query(default=True),
    min_score: float | None = Query(default=None, ge=0.0, le=100.0),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[JobWithMatchResponse]:
    """Return discovered jobs joined with their compatibility scores, excluding <55 by default."""
    stmt = (
        select(JobListing, JobMatch)
        .outerjoin(JobMatch, JobMatch.job_id == JobListing.id)
        .where(JobListing.is_expired.is_(False))
    )
    if not include_mock:
        stmt = stmt.where(JobListing.is_mock.is_(False))
    if category:
        stmt = stmt.where(JobMatch.category == category)
    elif not include_excluded:
        stmt = stmt.where((JobMatch.category.is_(None)) | (JobMatch.category != "Excluded"))
    if min_score is not None:
        stmt = stmt.where(JobMatch.total_score >= min_score)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            JobListing.title.ilike(pattern)
            | JobListing.company_name.ilike(pattern)
            | JobListing.location.ilike(pattern)
        )

    stmt = stmt.order_by(JobMatch.total_score.desc().nulls_last(), JobListing.discovered_at.desc()).limit(limit)
    rows = db.execute(stmt).all()
    return [
        JobWithMatchResponse(
            job=_serialize_job(job),
            match=_serialize_match(match) if match else None,
        )
        for job, match in rows
    ]


@router.get("/jobs/{job_id}", response_model=JobWithMatchResponse)
def get_job_with_match(
    job_id: uuid.UUID,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> JobWithMatchResponse:
    """Return full job details and weighted compatibility breakdown."""
    row = db.execute(
        select(JobListing, JobMatch)
        .outerjoin(JobMatch, JobMatch.job_id == JobListing.id)
        .where(JobListing.id == job_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    job, match = row
    return JobWithMatchResponse(
        job=_serialize_job(job),
        match=_serialize_match(match) if match else None,
    )


@router.get("/weights", response_model=MatchingWeightsPayload)
def get_matching_weights(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> MatchingWeightsPayload:
    """Return active matching weight distribution."""
    setting = db.scalar(select(SystemSetting).limit(1))
    if setting is None:
        return MatchingWeightsPayload()
    return MatchingWeightsPayload(
        weight_skills=setting.weight_skills,
        weight_experience=setting.weight_experience,
        weight_responsibilities=setting.weight_responsibilities,
        weight_projects_domain=setting.weight_projects_domain,
        weight_preferences=setting.weight_preferences,
    )


@router.put("/weights", response_model=MatchingWeightsPayload)
def update_matching_weights(
    payload: MatchingWeightsPayload,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> MatchingWeightsPayload:
    """Persist custom weighted scoring percentages (must sum to 1.0)."""
    setting = db.scalar(select(SystemSetting).limit(1))
    if setting is None:
        setting = SystemSetting(setting_key="default")
        db.add(setting)
    setting.weight_skills = payload.weight_skills
    setting.weight_experience = payload.weight_experience
    setting.weight_responsibilities = payload.weight_responsibilities
    setting.weight_projects_domain = payload.weight_projects_domain
    setting.weight_preferences = payload.weight_preferences
    db.commit()
    db.refresh(setting)
    return MatchingWeightsPayload(
        weight_skills=setting.weight_skills,
        weight_experience=setting.weight_experience,
        weight_responsibilities=setting.weight_responsibilities,
        weight_projects_domain=setting.weight_projects_domain,
        weight_preferences=setting.weight_preferences,
    )
