"""Candidate Vault & Resume Management API routes."""

from datetime import UTC, datetime
from typing import Annotated
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_app_settings, get_current_user_email, get_db_session
from app.core.config import Settings
from app.models.candidate import CandidateProfile, CandidateSkill, Resume
from app.schemas.candidate import (
    CandidateProfileResponse,
    CandidateProfileUpdate,
    CandidateSkillResponse,
    CandidateVaultResponse,
    ResumeResponse,
    SignedUrlResponse,
)
from app.services.llm import get_llm_provider
from app.services.resume import (
    ResumeValidationError,
    compute_sha256,
    extract_pdf_text,
    parse_resume_text,
    validate_pdf_upload,
)
from app.services.storage import (
    LocalStorageProvider,
    StorageError,
    auto_sync_to_mongo_safe,
    get_storage_provider,
)

router = APIRouter(prefix="/candidate", tags=["candidate"])


def _get_or_create_profile(db: Session) -> CandidateProfile:
    """Return the single candidate profile row, creating a blank draft if absent."""
    profile = db.scalar(
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
        .limit(1)
    )
    if profile is None:
        profile = CandidateProfile()
        db.add(profile)
        db.flush()
    return profile


def _serialize_resume(resume: Resume) -> ResumeResponse:
    return ResumeResponse(
        id=resume.id,
        version_label=resume.version_label,
        original_filename=resume.original_filename,
        storage_backend=resume.storage_backend,
        file_size_bytes=resume.file_size_bytes,
        sha256_checksum=resume.sha256_checksum,
        extracted_text=resume.extracted_text,
        parsed_data_json=resume.parsed_data_json,
        is_active=resume.is_active,
        is_verified=resume.is_verified,
        created_at=resume.created_at,
    )


def _serialize_vault(profile: CandidateProfile | None) -> CandidateVaultResponse:
    if profile is None:
        return CandidateVaultResponse(profile=None, skills=[], resumes=[])

    profile_dto = CandidateProfileResponse(
        id=profile.id,
        full_name=profile.full_name,
        email=profile.email,
        phone=profile.phone,
        location=profile.location,
        years_of_experience=profile.years_of_experience,
        headline=profile.headline,
        summary=profile.summary,
        linkedin_url=profile.linkedin_url,
        github_url=profile.github_url,
        portfolio_url=profile.portfolio_url,
        default_cover_letter=profile.default_cover_letter,
        work_authorization=profile.work_authorization,
        notice_period=profile.notice_period,
        expected_salary_text=profile.expected_salary_text,
        willing_to_relocate=profile.willing_to_relocate,
        education_json=profile.education_json,
        experience_json=profile.experience_json,
        projects_json=profile.projects_json,
        common_answers_json=profile.common_answers_json,
        is_verified=profile.is_verified,
        verified_at=profile.verified_at,
        updated_at=profile.updated_at,
    )
    skills_dto = [
        CandidateSkillResponse(
            id=skill.id,
            skill_name=skill.skill_name,
            normalized_name=skill.normalized_name,
            category=skill.category,
            years_used=skill.years_used,
            proficiency=skill.proficiency,
        )
        for skill in profile.skills
    ]
    resumes_dto = [_serialize_resume(resume) for resume in profile.resumes]
    return CandidateVaultResponse(profile=profile_dto, skills=skills_dto, resumes=resumes_dto)


@router.get("/vault", response_model=CandidateVaultResponse)
def get_candidate_vault(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
) -> CandidateVaultResponse:
    """Fetch the single candidate's verified vault, skills, and resume versions."""
    profile = db.scalar(
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
        .limit(1)
    )
    return _serialize_vault(profile)


@router.put("/vault", response_model=CandidateVaultResponse)
def update_candidate_vault(
    payload: CandidateProfileUpdate,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CandidateVaultResponse:
    """Save and verify candidate profile details, declarations, and skills."""
    profile = _get_or_create_profile(db)

    profile.full_name = payload.full_name.strip()
    profile.email = payload.email.strip()
    profile.phone = payload.phone.strip()
    profile.location = payload.location.strip()
    profile.years_of_experience = payload.years_of_experience
    profile.headline = payload.headline.strip()
    profile.summary = payload.summary.strip()
    profile.linkedin_url = payload.linkedin_url.strip()
    profile.github_url = payload.github_url.strip()
    profile.portfolio_url = payload.portfolio_url.strip()
    profile.default_cover_letter = payload.default_cover_letter.strip()
    profile.work_authorization = payload.work_authorization.strip()
    profile.notice_period = payload.notice_period.strip()
    profile.expected_salary_text = payload.expected_salary_text.strip()
    profile.willing_to_relocate = payload.willing_to_relocate
    profile.education_json = payload.education_json
    profile.experience_json = payload.experience_json
    profile.projects_json = payload.projects_json
    profile.common_answers_json = {
        str(k).strip(): str(v).strip()
        for k, v in payload.common_answers_json.items()
        if str(k).strip()
    }
    profile.is_verified = payload.is_verified
    profile.verified_at = datetime.now(UTC) if payload.is_verified else None

    # Replace skills cleanly with deduplicated normalized entries
    profile.skills.clear()
    seen_skills: set[str] = set()
    for item in payload.skills:
        clean_name = item.skill_name.strip()
        norm = clean_name.lower()
        if not clean_name or norm in seen_skills:
            continue
        seen_skills.add(norm)
        profile.skills.append(
            CandidateSkill(
                skill_name=clean_name,
                normalized_name=norm,
                category=item.category.strip() or "technical",
                years_used=item.years_used,
                proficiency=item.proficiency.strip(),
            )
        )

    if payload.is_verified:
        for resume in profile.resumes:
            if resume.is_active:
                resume.is_verified = True

    db.commit()
    db.refresh(profile)
    reloaded = db.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.id == profile.id)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
    )
    auto_sync_to_mongo_safe(db, settings)
    return _serialize_vault(reloaded)


@router.post("/resumes", response_model=CandidateVaultResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    file: UploadFile = File(...),
    version_label: str = Form(default=""),
    set_active: bool = Form(default=True),
    use_llm_enrichment: bool = Form(default=False),
) -> CandidateVaultResponse:
    """Validate and upload a resume PDF, extract text, parse facts, and store securely."""
    content = await file.read()
    try:
        safe_name = validate_pdf_upload(
            filename=file.filename or "resume.pdf",
            content=content,
            max_mb=settings.max_resume_upload_mb,
        )
        extracted_text = extract_pdf_text(content)
    except ResumeValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    llm = get_llm_provider(settings)
    parsed = parse_resume_text(
        extracted_text=extracted_text,
        llm_provider=llm,
        use_llm_enrichment=use_llm_enrichment,
    )

    storage = get_storage_provider(settings)
    storage_key = f"resumes/{uuid.uuid4()}_{safe_name}"
    try:
        saved_key = storage.save_bytes(storage_key, content, content_type="application/pdf")
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    profile = _get_or_create_profile(db)
    if set_active:
        for existing in profile.resumes:
            existing.is_active = False

    label = version_label.strip() or f"v{len(profile.resumes) + 1} - {safe_name}"
    resume = Resume(
        profile_id=profile.id,
        version_label=label[:120],
        original_filename=safe_name[:255],
        storage_backend=storage.backend_name,
        storage_key=saved_key,
        file_size_bytes=len(content),
        sha256_checksum=compute_sha256(content),
        extracted_text=extracted_text,
        parsed_data_json=parsed.to_dict(),
        is_active=set_active,
        is_verified=False,
    )
    db.add(resume)

    # Pre-fill empty profile fields without clobbering user-edited values
    if not profile.full_name and parsed.full_name:
        profile.full_name = parsed.full_name
    if not profile.email and parsed.email:
        profile.email = parsed.email
    if not profile.phone and parsed.phone:
        profile.phone = parsed.phone
    if not profile.location and parsed.location:
        profile.location = parsed.location
    if profile.years_of_experience == 0.0 and parsed.years_of_experience > 0.0:
        profile.years_of_experience = parsed.years_of_experience
    if not profile.headline and parsed.headline:
        profile.headline = parsed.headline
    if not profile.summary and parsed.summary:
        profile.summary = parsed.summary
    if not profile.linkedin_url and parsed.linkedin_url:
        profile.linkedin_url = parsed.linkedin_url
    if not profile.github_url and parsed.github_url:
        profile.github_url = parsed.github_url
    if not profile.portfolio_url and parsed.portfolio_url:
        profile.portfolio_url = parsed.portfolio_url
    if not profile.experience_json and parsed.experience:
        profile.experience_json = parsed.experience
    if not profile.education_json and parsed.education:
        profile.education_json = parsed.education
    if not profile.projects_json and parsed.projects:
        profile.projects_json = parsed.projects

    existing_skill_norms = {s.normalized_name for s in profile.skills}
    for skill in parsed.skills:
        if skill["normalized_name"] not in existing_skill_norms:
            existing_skill_norms.add(skill["normalized_name"])
            profile.skills.append(
                CandidateSkill(
                    skill_name=skill["skill_name"],
                    normalized_name=skill["normalized_name"],
                    category=skill["category"],
                )
            )

    db.commit()
    reloaded = db.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.id == profile.id)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
    )
    auto_sync_to_mongo_safe(db, settings)
    return _serialize_vault(reloaded)


@router.patch("/resumes/{resume_id}/activate", response_model=CandidateVaultResponse)
def activate_resume(
    resume_id: uuid.UUID,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> CandidateVaultResponse:
    """Mark the specified resume version as active."""
    resume = db.scalar(select(Resume).where(Resume.id == resume_id))
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    profile = db.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.id == resume.profile_id)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
    )
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate profile not found.")

    for item in profile.resumes:
        item.is_active = item.id == resume_id
    db.commit()

    reloaded = db.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.id == profile.id)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
    )
    auto_sync_to_mongo_safe(db, settings)
    return _serialize_vault(reloaded)


@router.delete("/resumes/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(
    resume_id: uuid.UUID,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> None:
    """Delete a resume version from both database and configured storage."""
    resume = db.scalar(select(Resume).where(Resume.id == resume_id))
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    storage = get_storage_provider(settings)
    if resume.storage_backend == storage.backend_name:
        try:
            storage.delete(resume.storage_key)
        except StorageError:
            pass

    was_active = resume.is_active
    profile_id = resume.profile_id
    db.delete(resume)
    db.flush()

    if was_active:
        next_resume = db.scalar(
            select(Resume)
            .where(Resume.profile_id == profile_id)
            .order_by(Resume.created_at.desc())
            .limit(1)
        )
        if next_resume is not None:
            next_resume.is_active = True

    db.commit()


@router.get("/resumes/{resume_id}/preview-url", response_model=SignedUrlResponse)
def get_resume_preview_url(
    resume_id: uuid.UUID,
    _: Annotated[str, Depends(get_current_user_email)],
    db: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SignedUrlResponse:
    """Return a short-lived signed URL for securely previewing the stored PDF."""
    resume = db.scalar(select(Resume).where(Resume.id == resume_id))
    if resume is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    storage = get_storage_provider(settings)
    try:
        signed_url = storage.create_signed_url(
            resume.storage_key,
            expires_in_seconds=settings.s3_signed_url_expire_seconds,
        )
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return SignedUrlResponse(
        url=signed_url,
        expires_in=settings.s3_signed_url_expire_seconds,
    )


@router.get("/resumes/local-download")
def download_local_signed_resume(
    settings: Annotated[Settings, Depends(get_app_settings)],
    key: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
) -> Response:
    """Serve a locally stored resume PDF when a valid HMAC signed URL is presented."""
    if settings.storage_backend != "local":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Local download disabled.")

    storage = get_storage_provider(settings)
    if not isinstance(storage, LocalStorageProvider):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Local download disabled.")

    if not storage.verify_signed_params(key, expires, sig):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired signed URL.")

    try:
        pdf_bytes = storage.read_bytes(key)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="resume.pdf"'},
    )
