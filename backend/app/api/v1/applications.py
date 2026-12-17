"""Application preparation, tailored packet inspection, and answer completion routes."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.agents.application_graph import run_application_submission
from app.agents.matching_graph import run_matching_workflow
from app.api.deps import get_app_settings, get_current_user_email, get_db_session
from app.core.config import Settings
from app.models.applications import (
    Application,
    ApplicationAnswer,
    ApplicationLog,
    TailoredDocument,
)
from app.models.candidate import CandidateProfile, Resume
from app.models.jobs import JobListing, JobMatch
from app.models.system import ApiUsage, SystemSetting
from app.schemas.applications import (
    ApplicationAnswerResponse,
    ApplicationDetailResponse,
    ApplicationHistoryItemResponse,
    ApplicationLogResponse,
    ApplicationSummaryResponse,
    AutoApplyStatusResponse,
    AutoApplyToggleRequest,
    BatchAutoApplyResponse,
    BatchPrepareResponse,
    MarkManualSubmittedRequest,
    PrepareApplicationRequest,
    PrepareShortlistRequest,
    TailoredDocumentResponse,
    UpdateApplicationAnswersRequest,
    UpdateApplicationStatusRequest,
)
from app.schemas.system import DashboardMetricsResponse
from app.services.apply import (
    MappedAnswerItem,
    check_duplicate_application,
    count_submitted_today_ist,
    evaluate_application_eligibility,
    generate_tailored_cover_letter,
    generate_tailored_resume,
    map_application_fields,
)
from app.services.discovery.date_utils import DATE_VERIFIED, IST
from app.services.llm import get_llm_provider
from app.services.storage import StorageProvider, get_storage_provider
from app.services.tracking import export_applications_csv, export_applications_xlsx

router = APIRouter(prefix="/applications", tags=["applications"])


def _serialize_summary(
    app_row: Application,
    job: JobListing,
    match: JobMatch | None,
    resume_version: str = "",
) -> ApplicationSummaryResponse:
    return ApplicationSummaryResponse(
        id=app_row.id,
        job_id=job.id,
        company_name=job.company_name,
        job_title=job.title,
        source_name=job.source_name,
        origin_platform=job.origin_platform,
        original_url=job.original_url,
        match_score=match.total_score if match else None,
        posted_at_ist=job.posted_at_ist,
        resume_version=resume_version,
        status=app_row.status,
        application_method=app_row.application_method,
        eligibility_passed=app_row.eligibility_passed,
        blocker_reason=app_row.blocker_reason,
        confirmation_ref=app_row.confirmation_ref,
        submitted_at=app_row.submitted_at,
        updated_at=app_row.updated_at,
    )


def _serialize_doc(
    doc: TailoredDocument | None,
    storage: StorageProvider,
    ttl_seconds: int,
) -> TailoredDocumentResponse | None:
    if doc is None:
        return None
    signed_url = storage.create_signed_url(doc.storage_key, expires_in_seconds=ttl_seconds)
    return TailoredDocumentResponse(
        id=doc.id,
        doc_type=doc.doc_type,
        content_text=doc.content_text,
        signed_download_url=signed_url,
        llm_generated=doc.llm_generated,
        created_at=doc.created_at,
    )


def _prepare_single_application(
    *,
    db: Session,
    settings: Settings,
    job: JobListing,
    profile: CandidateProfile,
    payload: PrepareApplicationRequest,
) -> Application:
    active_resume = next((r for r in profile.resumes if r.is_active), None)
    match = db.scalar(select(JobMatch).where(JobMatch.job_id == job.id))

    existing_for_job = db.scalar(select(Application).where(Application.job_id == job.id))
    if existing_for_job is not None:
        return existing_for_job

    dup = check_duplicate_application(db, job)
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate application blocked (existing application {dup.id} is {dup.status}).",
        )

    storage = get_storage_provider(settings)
    llm = get_llm_provider(settings)

    tailored_resume_payload = generate_tailored_resume(profile, active_resume, job, match)
    resume_key = f"tailored/{job.id}/resume_{uuid.uuid4().hex[:8]}.pdf"
    storage.save_bytes(resume_key, tailored_resume_payload.pdf_bytes, content_type="application/pdf")
    tailored_resume_doc = TailoredDocument(
        job_id=job.id,
        profile_id=profile.id,
        base_resume_id=active_resume.id if active_resume else None,
        doc_type="tailored_resume",
        storage_backend=storage.backend_name,
        storage_key=resume_key,
        content_text=tailored_resume_payload.content_text,
        structured_json=tailored_resume_payload.structured_json,
        llm_generated=tailored_resume_payload.llm_generated,
    )
    db.add(tailored_resume_doc)

    cover_payload = generate_tailored_cover_letter(
        profile, job, match, llm_provider=llm, use_llm=payload.use_llm
    )
    cover_key = f"tailored/{job.id}/cover_{uuid.uuid4().hex[:8]}.pdf"
    storage.save_bytes(cover_key, cover_payload.pdf_bytes, content_type="application/pdf")
    cover_doc = TailoredDocument(
        job_id=job.id,
        profile_id=profile.id,
        base_resume_id=active_resume.id if active_resume else None,
        doc_type="cover_letter",
        storage_backend=storage.backend_name,
        storage_key=cover_key,
        content_text=cover_payload.content_text,
        structured_json=cover_payload.structured_json,
        llm_generated=cover_payload.llm_generated,
    )
    db.add(cover_doc)
    db.flush()

    mapped_fields, mapped_answers = map_application_fields(
        profile=profile,
        job=job,
        cover_letter_text=cover_payload.content_text,
        extra_questions=[q.model_dump() for q in payload.extra_questions],
        llm_provider=llm,
        allow_llm_for_open_questions=payload.use_llm,
    )

    eligibility = evaluate_application_eligibility(
        db=db,
        settings=settings,
        profile=profile,
        active_resume=active_resume,
        job=job,
        answers=mapped_answers,
    )

    app_row = Application(
        job_id=job.id,
        profile_id=profile.id,
        resume_id=active_resume.id if active_resume else None,
        tailored_resume_id=tailored_resume_doc.id,
        cover_letter_id=cover_doc.id,
        status=eligibility.recommended_status,
        application_method=job.application_method,
        eligibility_passed=eligibility.eligible_for_auto_submit,
        eligibility_reasons_json=eligibility.reasons,
        mapped_fields_json=mapped_fields,
        blocker_reason=eligibility.blocker_reason,
        dedup_key=job.dedup_fingerprint,
    )
    db.add(app_row)
    db.flush()

    for ans in mapped_answers:
        db.add(
            ApplicationAnswer(
                application_id=app_row.id,
                field_name=ans.field_name,
                question_label=ans.question_label,
                answer_value=ans.answer_value,
                source=ans.source,
                is_sensitive=ans.is_sensitive,
                needs_user_input=ans.needs_user_input,
            )
        )

    db.add(
        ApplicationLog(
            application_id=app_row.id,
            stage="prepare_packet",
            level="info" if eligibility.recommended_status != "MANUAL_ACTION_REQUIRED" else "warning",
            message=f"Application packet prepared with status {eligibility.recommended_status}.",
            details_json={"reasons": eligibility.reasons},
        )
    )
    db.commit()
    db.refresh(app_row)
    return app_row


@router.post("/prepare/{job_id}", response_model=ApplicationDetailResponse, status_code=status.HTTP_201_CREATED)
def prepare_application_for_job(
    job_id: uuid.UUID,
    payload: PrepareApplicationRequest,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ApplicationDetailResponse:
    """Prepare tailored resume, cover letter, field mappings, and eligibility for a job."""
    job = db.scalar(select(JobListing).where(JobListing.id == job_id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    profile = db.scalar(
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
        .limit(1)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Candidate Vault is empty. Save your Candidate Vault first.",
        )

    app_row = _prepare_single_application(
        db=db,
        settings=settings,
        job=job,
        profile=profile,
        payload=payload,
    )
    return get_application_detail(app_row.id, _, db, settings)


def _ensure_unscored_jobs_matched(
    db: Session,
    settings: Settings,
    *,
    use_llm: bool = False,
) -> None:
    """Run deterministic/LLM matching if active jobs exist without JobMatch records."""
    unmatched = db.scalar(
        select(JobListing.id)
        .outerjoin(JobMatch, JobMatch.job_id == JobListing.id)
        .where(JobListing.is_expired.is_(False), JobMatch.id.is_(None))
        .limit(1)
    )
    if unmatched is not None:
        run_matching_workflow(db=db, settings=settings, use_llm_enrichment=use_llm)


def _prepare_shortlist_packets(
    *,
    db: Session,
    settings: Settings,
    profile: CandidateProfile,
    min_score: float = 70.0,
    use_llm: bool = False,
) -> tuple[list[ApplicationSummaryResponse], int]:
    """Ensure jobs are matched and prepare top eligible packets, prioritizing auto-applyable routes."""
    _ensure_unscored_jobs_matched(db, settings, use_llm=use_llm)

    sys_setting = db.scalar(select(SystemSetting).limit(1))
    cap = (
        min(settings.max_tailored_resumes_per_search, sys_setting.max_tailored_resumes_per_search)
        if sys_setting
        else settings.max_tailored_resumes_per_search
    )

    candidates = db.execute(
        select(JobListing, JobMatch)
        .join(JobMatch, JobMatch.job_id == JobListing.id)
        .where(
            JobListing.is_expired.is_(False),
            JobMatch.hard_filter_passed.is_(True),
            JobMatch.total_score >= min_score,
        )
        .order_by(
            (JobListing.application_method != "manual_only").desc(),
            JobMatch.total_score.desc(),
        )
    ).all()

    summaries: list[ApplicationSummaryResponse] = []
    skipped_cap = 0
    for job, match in candidates:
        existing = db.scalar(select(Application).where(Application.job_id == job.id))
        if existing is not None:
            continue
        if len(summaries) >= cap:
            skipped_cap += 1
            continue
        if check_duplicate_application(db, job) is not None:
            continue
        app_row = _prepare_single_application(
            db=db,
            settings=settings,
            job=job,
            profile=profile,
            payload=PrepareApplicationRequest(use_llm=use_llm),
        )
        summaries.append(_serialize_summary(app_row, job, match))
    return summaries, skipped_cap


@router.post("/prepare-shortlist", response_model=BatchPrepareResponse)
def prepare_shortlisted_applications(
    payload: PrepareShortlistRequest,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> BatchPrepareResponse:
    """Prepare packets for top matched jobs up to MAX_TAILORED_RESUMES_PER_SEARCH."""
    profile = db.scalar(
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
        .limit(1)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Candidate Vault is empty. Save your Candidate Vault first.",
        )

    try:
        summaries, skipped_cap = _prepare_shortlist_packets(
            db=db,
            settings=settings,
            profile=profile,
            min_score=payload.min_score,
            use_llm=payload.use_llm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return BatchPrepareResponse(
        prepared_count=len(summaries),
        skipped_cap=skipped_cap,
        applications=summaries,
    )


@router.get("", response_model=list[ApplicationSummaryResponse])
def list_applications(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    sort_by: Literal["updated_at", "match_score", "posted_at", "submitted_at", "company_name"] = Query(default="updated_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
) -> list[ApplicationSummaryResponse]:
    """List prepared and tracked applications with filtering and sorting."""
    stmt = (
        select(Application, JobListing, JobMatch, Resume)
        .join(JobListing, JobListing.id == Application.job_id)
        .outerjoin(JobMatch, JobMatch.job_id == JobListing.id)
        .outerjoin(Resume, Resume.id == Application.resume_id)
    )
    if status_filter:
        stmt = stmt.where(Application.status == status_filter)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            JobListing.title.ilike(pattern)
            | JobListing.company_name.ilike(pattern)
            | JobListing.origin_platform.ilike(pattern)
        )

    sort_col_map = {
        "updated_at": Application.updated_at,
        "match_score": JobMatch.total_score,
        "posted_at": JobListing.posted_at_ist,
        "submitted_at": Application.submitted_at,
        "company_name": JobListing.company_name,
    }
    col = sort_col_map[sort_by]
    order_expr = col.asc().nulls_last() if sort_dir == "asc" else col.desc().nulls_last()
    stmt = stmt.order_by(order_expr)

    rows = db.execute(stmt).all()
    return [
        _serialize_summary(
            app_row,
            job,
            match,
            resume_version=resume.version_label if resume else "",
        )
        for app_row, job, match, resume in rows
    ]


@router.get("/dashboard-metrics", response_model=DashboardMetricsResponse)
def get_dashboard_metrics(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DashboardMetricsResponse:
    """Return real-time Phase 1-7 dashboard summary metrics."""
    now_ist_dt = datetime.now(IST)
    day_start_ist = now_ist_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    day_start_utc = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    month_start_utc = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    jobs_today = (
        db.scalar(
            select(func.count(JobListing.id)).where(
                JobListing.discovered_at >= day_start_ist,
                JobListing.is_expired.is_(False),
            )
        )
        or 0
    )
    verified_fresh = (
        db.scalar(
            select(func.count(JobListing.id)).where(
                JobListing.date_verification_status == DATE_VERIFIED,
                JobListing.is_expired.is_(False),
            )
        )
        or 0
    )
    strong_matches = (
        db.scalar(
            select(func.count(JobMatch.id)).where(
                JobMatch.hard_filter_passed.is_(True),
                JobMatch.total_score >= 70.0,
            )
        )
        or 0
    )
    submitted_count = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.status.in_(["SUBMITTED", "CONFIRMED"])
            )
        )
        or 0
    )
    confirmed_count = (
        db.scalar(
            select(func.count(Application.id)).where(Application.status == "CONFIRMED")
        )
        or 0
    )
    failed_count = (
        db.scalar(
            select(func.count(Application.id)).where(Application.status == "FAILED")
        )
        or 0
    )
    manual_count = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.status == "MANUAL_ACTION_REQUIRED"
            )
        )
        or 0
    )
    daily_spend = (
        db.scalar(
            select(func.coalesce(func.sum(ApiUsage.estimated_cost_usd), 0.0)).where(
                ApiUsage.created_at >= day_start_utc
            )
        )
        or 0.0
    )
    monthly_spend = (
        db.scalar(
            select(func.coalesce(func.sum(ApiUsage.estimated_cost_usd), 0.0)).where(
                ApiUsage.created_at >= month_start_utc
            )
        )
        or 0.0
    )

    return DashboardMetricsResponse(
        jobs_discovered_today=jobs_today,
        verified_fresh_jobs=verified_fresh,
        strong_matches=strong_matches,
        applications_submitted=submitted_count,
        applications_confirmed=confirmed_count,
        failed_applications=failed_count,
        manual_actions_required=manual_count,
        api_expenditure_today_usd=round(float(daily_spend), 4),
        api_expenditure_month_usd=round(float(monthly_spend), 4),
    )


@router.get("/history", response_model=list[ApplicationHistoryItemResponse])
def get_application_history(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    limit: int = Query(default=100, ge=1, le=300),
) -> list[ApplicationHistoryItemResponse]:
    """Return chronological audit trail of application preparation and submission events."""
    rows = db.execute(
        select(ApplicationLog, Application, JobListing)
        .join(Application, Application.id == ApplicationLog.application_id)
        .join(JobListing, JobListing.id == Application.job_id)
        .order_by(ApplicationLog.created_at.desc())
        .limit(limit)
    ).all()

    return [
        ApplicationHistoryItemResponse(
            id=log.id,
            application_id=app_row.id,
            company_name=job.company_name,
            job_title=job.title,
            application_status=app_row.status,
            stage=log.stage,
            level=log.level,
            message=log.message,
            created_at=log.created_at,
        )
        for log, app_row, job in rows
    ]


@router.get("/export")
def export_applications(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    format: Literal["csv", "xlsx"] = Query(default="csv"),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
) -> Response:
    """Export filtered applications as CSV or Excel (.xlsx)."""
    items = list_applications(
        _,
        db,
        status_filter=status_filter,
        q=q,
        sort_by="updated_at",
        sort_dir="desc",
    )
    rows = [
        {
            "company_name": item.company_name,
            "job_title": item.job_title,
            "match_score": item.match_score,
            "source_name": item.source_name,
            "origin_platform": item.origin_platform,
            "posted_at_ist": item.posted_at_ist.isoformat() if item.posted_at_ist else "",
            "submitted_at": item.submitted_at.isoformat() if item.submitted_at else "",
            "resume_version": item.resume_version,
            "status": item.status,
            "confirmation_ref": item.confirmation_ref,
            "blocker_reason": item.blocker_reason,
            "original_url": item.original_url,
        }
        for item in items
    ]

    if format == "xlsx":
        content = export_applications_xlsx(rows)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="jobpilot_applications.xlsx"'},
        )

    content = export_applications_csv(rows)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="jobpilot_applications.csv"'},
    )


@router.get("/{application_id}", response_model=ApplicationDetailResponse)
def get_application_detail(
    application_id: uuid.UUID,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ApplicationDetailResponse:
    """Fetch complete prepared packet, documents, mapped answers, and audit logs."""
    app_row = db.scalar(
        select(Application)
        .where(Application.id == application_id)
        .options(selectinload(Application.answers), selectinload(Application.logs))
    )
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    job = db.scalar(select(JobListing).where(JobListing.id == app_row.job_id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked job not found.")
    match = db.scalar(select(JobMatch).where(JobMatch.job_id == job.id))

    tailored_resume = (
        db.scalar(select(TailoredDocument).where(TailoredDocument.id == app_row.tailored_resume_id))
        if app_row.tailored_resume_id
        else None
    )
    cover_letter = (
        db.scalar(select(TailoredDocument).where(TailoredDocument.id == app_row.cover_letter_id))
        if app_row.cover_letter_id
        else None
    )

    storage = get_storage_provider(settings)
    ttl = settings.s3_signed_url_expire_seconds

    return ApplicationDetailResponse(
        summary=_serialize_summary(app_row, job, match),
        eligibility_reasons=app_row.eligibility_reasons_json,
        mapped_fields=app_row.mapped_fields_json,
        tailored_resume=_serialize_doc(tailored_resume, storage, ttl),
        cover_letter=_serialize_doc(cover_letter, storage, ttl),
        answers=[
            ApplicationAnswerResponse(
                id=a.id,
                field_name=a.field_name,
                question_label=a.question_label,
                answer_value=a.answer_value,
                source=a.source,
                is_sensitive=a.is_sensitive,
                needs_user_input=a.needs_user_input,
            )
            for a in app_row.answers
        ],
        logs=[
            ApplicationLogResponse(
                id=log.id,
                stage=log.stage,
                level=log.level,
                message=log.message,
                created_at=log.created_at,
            )
            for log in app_row.logs
        ],
    )


@router.patch("/{application_id}/answers", response_model=ApplicationDetailResponse)
def update_application_answers(
    application_id: uuid.UUID,
    payload: UpdateApplicationAnswersRequest,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ApplicationDetailResponse:
    """Save user-provided answers for missing fields and re-evaluate eligibility."""
    app_row = db.scalar(
        select(Application)
        .where(Application.id == application_id)
        .options(selectinload(Application.answers))
    )
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    profile = db.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.id == app_row.profile_id)
        .options(selectinload(CandidateProfile.resumes))
    )
    job = db.scalar(select(JobListing).where(JobListing.id == app_row.job_id))
    if profile is None or job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked profile/job missing.")

    updates = {item.field_name: item for item in payload.answers}
    mapped_fields = dict(app_row.mapped_fields_json)
    vault_answers = dict(profile.common_answers_json or {})

    for ans in app_row.answers:
        upd = updates.get(ans.field_name)
        if upd and upd.answer_value.strip():
            clean_val = upd.answer_value.strip()
            ans.answer_value = clean_val
            ans.source = "candidate_vault"
            ans.needs_user_input = False
            mapped_fields[ans.field_name] = clean_val

            if upd.save_to_vault:
                if ans.field_name == "work_authorization":
                    profile.work_authorization = clean_val
                elif ans.field_name == "notice_period":
                    profile.notice_period = clean_val
                elif ans.field_name == "expected_salary":
                    profile.expected_salary_text = clean_val
                elif ans.field_name == "willing_to_relocate":
                    profile.willing_to_relocate = clean_val.lower() in {"yes", "true", "1"}
                elif ans.field_name == "phone":
                    profile.phone = clean_val
                else:
                    vault_answers[ans.question_label] = clean_val

    profile.common_answers_json = vault_answers
    app_row.mapped_fields_json = mapped_fields

    active_resume = next((r for r in profile.resumes if r.is_active), None)
    answer_items = [
        MappedAnswerItem(
            field_name=a.field_name,
            question_label=a.question_label,
            answer_value=a.answer_value,
            source=a.source,
            is_sensitive=a.is_sensitive,
            needs_user_input=a.needs_user_input,
        )
        for a in app_row.answers
    ]
    eligibility = evaluate_application_eligibility(
        db=db,
        settings=settings,
        profile=profile,
        active_resume=active_resume,
        job=job,
        answers=answer_items,
        exclude_application_id=app_row.id,
    )
    app_row.status = eligibility.recommended_status
    app_row.eligibility_passed = eligibility.eligible_for_auto_submit
    app_row.eligibility_reasons_json = eligibility.reasons
    app_row.blocker_reason = eligibility.blocker_reason

    db.add(
        ApplicationLog(
            application_id=app_row.id,
            stage="answers_updated",
            level="info",
            message=f"Updated answers; eligibility re-evaluated to {eligibility.recommended_status}.",
            details_json={"reasons": eligibility.reasons},
        )
    )
    db.commit()
    return get_application_detail(app_row.id, _, db, settings)


@router.patch("/{application_id}/status", response_model=ApplicationDetailResponse)
def update_application_status(
    application_id: uuid.UUID,
    payload: UpdateApplicationStatusRequest,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ApplicationDetailResponse:
    """Update application status (e.g., REJECTED, WITHDRAWN, CONFIRMED) with audit logging."""
    app_row = db.scalar(select(Application).where(Application.id == application_id))
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    prev_status = app_row.status
    app_row.status = payload.status
    if payload.confirmation_ref.strip():
        app_row.confirmation_ref = payload.confirmation_ref.strip()
    if payload.status in {"SUBMITTED", "CONFIRMED"} and app_row.submitted_at is None:
        app_row.submitted_at = datetime.now(UTC)
    if payload.status in {"SUBMITTED", "CONFIRMED", "REJECTED", "WITHDRAWN"}:
        app_row.blocker_reason = ""

    db.add(
        ApplicationLog(
            application_id=app_row.id,
            stage="status_update",
            level="info",
            message=f"Status updated from {prev_status} to {payload.status}.",
            details_json={"notes": payload.notes},
        )
    )
    db.commit()
    return get_application_detail(app_row.id, _, db, settings)


@router.get("/auto-apply/status", response_model=AutoApplyStatusResponse)
def get_auto_apply_status(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AutoApplyStatusResponse:
    """Return current auto-apply pause switch and today's Asia/Kolkata submission count."""
    sys_setting = db.scalar(select(SystemSetting).limit(1))
    enabled = sys_setting.auto_apply_enabled if sys_setting else settings.auto_apply_enabled
    daily_limit = (
        min(settings.daily_application_limit, sys_setting.daily_application_limit)
        if sys_setting
        else settings.daily_application_limit
    )
    submitted_today = count_submitted_today_ist(db)
    return AutoApplyStatusResponse(
        auto_apply_enabled=enabled,
        submitted_today=submitted_today,
        daily_limit=daily_limit,
        remaining_today=max(0, daily_limit - submitted_today),
    )


@router.patch("/auto-apply/toggle", response_model=AutoApplyStatusResponse)
def toggle_auto_apply(
    payload: AutoApplyToggleRequest,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AutoApplyStatusResponse:
    """Immediately pause or enable automatic application submissions."""
    sys_setting = db.scalar(select(SystemSetting).limit(1))
    if sys_setting is None:
        sys_setting = SystemSetting(
            setting_key="default",
            daily_application_limit=settings.daily_application_limit,
        )
        db.add(sys_setting)
    sys_setting.auto_apply_enabled = payload.enabled
    db.commit()
    return get_auto_apply_status(_, db, settings)


@router.post("/{application_id}/submit", response_model=ApplicationDetailResponse)
def submit_single_application(
    application_id: uuid.UUID,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ApplicationDetailResponse:
    """Execute LangGraph Agent C on a prepared application packet."""
    try:
        run_application_submission(
            db=db,
            settings=settings,
            application_id=application_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return get_application_detail(application_id, _, db, settings)


@router.post("/auto-apply-batch", response_model=BatchAutoApplyResponse)
def run_auto_apply_batch(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> BatchAutoApplyResponse:
    """Match unscored jobs, prepare eligible packets if needed, and submit up to daily limit."""
    status_info = get_auto_apply_status(_, db, settings)
    if not status_info.auto_apply_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Auto-apply is paused. Enable Auto-Apply first to submit applications.",
        )

    profile = db.scalar(
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
        .limit(1)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Candidate Vault is empty. Upload your resume and save your Candidate Vault first.",
        )

    # Auto-match & auto-prepare eligible jobs (score >= 55) so 1-click Auto-Apply works seamlessly
    _prepare_shortlist_packets(
        db=db,
        settings=settings,
        profile=profile,
        min_score=55.0,
        use_llm=False,
    )

    candidates = db.scalars(
        select(Application)
        .join(JobListing, JobListing.id == Application.job_id)
        .where(Application.status.in_(["READY_TO_SUBMIT", "PREPARED"]))
        .order_by(
            (JobListing.application_method != "manual_only").desc(),
            Application.created_at.asc(),
        )
    ).all()

    summaries: list[ApplicationSummaryResponse] = []
    submitted_or_confirmed = 0
    manual_required = 0
    failed = 0

    for app_row in candidates:
        if count_submitted_today_ist(db) >= status_info.daily_limit:
            break
        updated = run_application_submission(
            db=db,
            settings=settings,
            application_id=app_row.id,
        )
        if updated.status in {"SUBMITTED", "CONFIRMED"}:
            submitted_or_confirmed += 1
        elif updated.status == "MANUAL_ACTION_REQUIRED":
            manual_required += 1
        elif updated.status == "FAILED":
            failed += 1

        job = db.scalar(select(JobListing).where(JobListing.id == updated.job_id))
        match = db.scalar(select(JobMatch).where(JobMatch.job_id == updated.job_id))
        if job is not None:
            summaries.append(_serialize_summary(updated, job, match))

    return BatchAutoApplyResponse(
        processed_count=len(summaries),
        submitted_or_confirmed=submitted_or_confirmed,
        manual_action_required=manual_required,
        failed=failed,
        applications=summaries,
    )


@router.post("/{application_id}/mark-manual-submitted", response_model=ApplicationDetailResponse)
def mark_manual_submitted(
    application_id: uuid.UUID,
    payload: MarkManualSubmittedRequest,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> ApplicationDetailResponse:
    """Record user-confirmed manual submission for a MANUAL_ACTION_REQUIRED job."""
    app_row = db.scalar(select(Application).where(Application.id == application_id))
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    app_row.status = "SUBMITTED"
    app_row.confirmation_ref = payload.confirmation_ref.strip() or "MANUAL-SUBMITTED"
    app_row.blocker_reason = ""
    app_row.submitted_at = datetime.now(UTC)
    db.add(
        ApplicationLog(
            application_id=app_row.id,
            stage="manual_submission",
            level="info",
            message=f"User confirmed manual submission ({app_row.confirmation_ref}).",
            details_json={"notes": payload.notes},
        )
    )
    db.commit()
    return get_application_detail(app_row.id, _, db, settings)
