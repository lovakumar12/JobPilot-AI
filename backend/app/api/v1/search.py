"""Job Discovery API routes: preferences, cost estimate, LangGraph runs, and job results."""

from typing import Annotated
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.discovery_graph import (
    compute_query_cache_key,
    estimate_search_cost,
    run_discovery_workflow,
)
from app.api.deps import get_app_settings, get_current_user_email, get_db_session
from app.core.config import Settings
from app.models.candidate import CandidateProfile
from app.models.jobs import JobListing, JobPreference, JobSearchRun
from app.schemas.search import (
    JobListingResponse,
    JobPreferenceResponse,
    JobSearchPreferencesPayload,
    JobSearchRunResponse,
    SearchEstimateResponse,
    SourceStatusResponse,
)
from app.services.discovery import JobSearchQuery
from app.services.discovery.adapters import build_all_adapters

router = APIRouter(prefix="/search", tags=["search"])


def _payload_to_query(payload: JobSearchPreferencesPayload) -> JobSearchQuery:
    return JobSearchQuery(
        titles=payload.titles,
        min_experience=payload.min_experience,
        max_experience=payload.max_experience,
        locations=payload.locations,
        date_filter=payload.date_filter,
        custom_days=payload.custom_days,
        employment_types=payload.employment_types,
        min_salary=payload.min_salary,
        target_count=payload.target_count,
        greenhouse_boards=payload.greenhouse_boards,
        lever_companies=payload.lever_companies,
        include_mock=payload.include_mock,
        include_unverified_dates=payload.include_unverified_dates,
    )


def _serialize_run(run: JobSearchRun) -> JobSearchRunResponse:
    return JobSearchRunResponse(
        id=run.id,
        status=run.status,
        title_variations_json=run.title_variations_json,
        sources_queried_json=run.sources_queried_json,
        total_fetched=run.total_fetched,
        total_deduplicated=run.total_deduplicated,
        total_verified_fresh=run.total_verified_fresh,
        total_saved=run.total_saved,
        estimated_cost_usd=run.estimated_cost_usd,
        actual_cost_usd=run.actual_cost_usd,
        progress_pct=run.progress_pct,
        current_step=run.current_step,
        error_message=run.error_message,
        created_at=run.created_at,
        started_at=run.started_at,
        completed_at=run.completed_at,
    )


@router.get("/sources", response_model=list[SourceStatusResponse])
def list_discovery_sources(
    _: Annotated[str, Depends(get_current_user_email)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> list[SourceStatusResponse]:
    """List all job discovery adapters and whether live credentials/boards are configured."""
    return [
        SourceStatusResponse(
            source_key=adapter.source_key,
            display_name=adapter.display_name,
            source_type=adapter.source_type,
            configured=adapter.is_configured(settings),
            supports_auto_apply=adapter.supports_auto_apply,
            estimated_cost_per_request_usd=adapter.estimated_cost_per_request_usd,
        )
        for adapter in build_all_adapters(settings)
    ]


@router.get("/preferences", response_model=JobPreferenceResponse)
def get_default_preferences(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> JobPreferenceResponse:
    """Return saved search preferences, seeding experience defaults from Candidate Vault."""
    pref = db.scalar(select(JobPreference).where(JobPreference.is_default.is_(True)).limit(1))
    if pref is None:
        profile = db.scalar(select(CandidateProfile).limit(1))
        exp = profile.years_of_experience if profile and profile.years_of_experience > 0 else 2.0
        pref = JobPreference(
            name="Default Search",
            titles_json=["AI Engineer", "ML Engineer", "GenAI Engineer", "LLM Engineer", "Python AI Engineer"],
            min_experience=max(0.0, exp - 1.0),
            max_experience=round(exp + 2.0, 1),
            locations_json=["Hyderabad", "Bengaluru", "Chennai", "Pune", "Mumbai", "India", "Remote"],
            date_filter="last_3_days",
            employment_types_json=["Full-time"],
            target_count=50,
            is_default=True,
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)

    return JobPreferenceResponse(
        id=pref.id,
        name=pref.name,
        titles=pref.titles_json,
        min_experience=pref.min_experience,
        max_experience=pref.max_experience,
        locations=pref.locations_json,
        date_filter=pref.date_filter,
        custom_days=pref.custom_days,
        employment_types=pref.employment_types_json,
        min_salary=pref.min_salary,
        target_count=pref.target_count,
    )


@router.put("/preferences", response_model=JobPreferenceResponse)
def save_default_preferences(
    payload: JobSearchPreferencesPayload,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> JobPreferenceResponse:
    """Persist default job search preferences."""
    pref = db.scalar(select(JobPreference).where(JobPreference.is_default.is_(True)).limit(1))
    if pref is None:
        pref = JobPreference(is_default=True)
        db.add(pref)

    pref.name = payload.name
    pref.titles_json = payload.titles
    pref.min_experience = payload.min_experience
    pref.max_experience = payload.max_experience
    pref.locations_json = payload.locations
    pref.date_filter = payload.date_filter
    pref.custom_days = payload.custom_days
    pref.employment_types_json = payload.employment_types
    pref.min_salary = payload.min_salary
    pref.target_count = payload.target_count
    db.commit()
    db.refresh(pref)

    return JobPreferenceResponse(
        id=pref.id,
        name=pref.name,
        titles=pref.titles_json,
        min_experience=pref.min_experience,
        max_experience=pref.max_experience,
        locations=pref.locations_json,
        date_filter=pref.date_filter,
        custom_days=pref.custom_days,
        employment_types=pref.employment_types_json,
        min_salary=pref.min_salary,
        target_count=pref.target_count,
    )


@router.post("/estimate", response_model=SearchEstimateResponse)
def estimate_search(
    payload: JobSearchPreferencesPayload,
    _: Annotated[str, Depends(get_current_user_email)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SearchEstimateResponse:
    """Estimate API calls and USD cost before running discovery."""
    estimate = estimate_search_cost(settings, _payload_to_query(payload))
    return SearchEstimateResponse(**estimate)


@router.post("/runs", response_model=JobSearchRunResponse, status_code=status.HTTP_201_CREATED)
def start_search_run(
    payload: JobSearchPreferencesPayload,
    background_tasks: BackgroundTasks,
    request: Request,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> JobSearchRunResponse:
    """Create and launch a LangGraph Job Discovery run."""
    query = _payload_to_query(payload)
    estimate = estimate_search_cost(settings, query)

    run = JobSearchRun(
        status="queued",
        preferences_json=payload.model_dump(),
        title_variations_json=estimate["title_variations"],
        sources_queried_json=[],
        query_cache_key=compute_query_cache_key(query),
        estimated_cost_usd=estimate["estimated_cost_usd"],
        progress_pct=5,
        current_step="Queued",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    session_factory = request.app.state.session_factory
    if payload.run_sync:
        run_discovery_workflow(
            run_id=run.id,
            query=query,
            settings=settings,
            session_factory=session_factory,
            force_refresh=payload.force_refresh,
        )
        db.expire_all()
        run = db.scalar(select(JobSearchRun).where(JobSearchRun.id == run.id)) or run
    else:
        background_tasks.add_task(
            run_discovery_workflow,
            run_id=run.id,
            query=query,
            settings=settings,
            session_factory=session_factory,
            force_refresh=payload.force_refresh,
        )

    return _serialize_run(run)


@router.get("/runs", response_model=list[JobSearchRunResponse])
def list_search_runs(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    limit: int = Query(default=10, ge=1, le=50),
) -> list[JobSearchRunResponse]:
    """List recent job discovery runs."""
    runs = db.scalars(
        select(JobSearchRun).order_by(JobSearchRun.created_at.desc()).limit(limit)
    ).all()
    return [_serialize_run(r) for r in runs]


@router.get("/runs/{run_id}", response_model=JobSearchRunResponse)
def get_search_run(
    run_id: uuid.UUID,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> JobSearchRunResponse:
    """Poll live discovery progress for a specific run."""
    run = db.scalar(select(JobSearchRun).where(JobSearchRun.id == run_id))
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search run not found.")
    return _serialize_run(run)


@router.get("/jobs", response_model=list[JobListingResponse])
def list_discovered_jobs(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    date_status: str | None = Query(default=None),
    source: str | None = Query(default=None),
    platform: str | None = Query(default=None),
    include_mock: bool = Query(default=True),
    q: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[JobListingResponse]:
    """Query discovered, deduplicated job listings with filters."""
    stmt = select(JobListing).where(JobListing.is_expired.is_(False))
    if not include_mock:
        stmt = stmt.where(JobListing.is_mock.is_(False))
    if date_status:
        stmt = stmt.where(JobListing.date_verification_status == date_status)
    if source:
        stmt = stmt.where(JobListing.source_name == source)
    if platform:
        stmt = stmt.where(JobListing.origin_platform == platform)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            JobListing.title.ilike(pattern)
            | JobListing.company_name.ilike(pattern)
            | JobListing.location.ilike(pattern)
        )

    stmt = stmt.order_by(JobListing.posted_at_ist.desc().nulls_last(), JobListing.discovered_at.desc()).limit(limit)
    rows = db.scalars(stmt).all()
    return [
        JobListingResponse(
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
        for row in rows
    ]
