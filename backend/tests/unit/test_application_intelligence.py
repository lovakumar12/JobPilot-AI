"""Unit tests for factual resume customization, field mapping, and eligibility rules."""

import uuid

import pytest

from app.core.config import Settings
from app.models.candidate import CandidateProfile, CandidateSkill
from app.models.jobs import JobListing
from app.services.apply import (
    FabricationGuardError,
    assert_no_fabricated_facts,
    evaluate_application_eligibility,
    generate_tailored_cover_letter,
    generate_tailored_resume,
    is_sensitive_question,
    map_application_fields,
)
from app.services.discovery import now_ist


def _sample_profile(with_declarations: bool = True) -> CandidateProfile:
    profile = CandidateProfile(
        id=uuid.uuid4(),
        full_name="Aarav Sharma",
        email="aarav@example.com",
        phone="+91 98765 43210",
        location="Bengaluru, India",
        years_of_experience=3.5,
        headline="AI Engineer",
        summary="Built RAG and LangGraph APIs in Python.",
        work_authorization="Authorized in India" if with_declarations else "",
        notice_period="30 days" if with_declarations else "",
        willing_to_relocate=True if with_declarations else None,
        common_answers_json={"Why AI?": "Passionate about applied LLMs."},
        is_verified=True,
    )
    profile.skills = [
        CandidateSkill(skill_name="Python", normalized_name="python", category="language"),
        CandidateSkill(skill_name="FastAPI", normalized_name="fastapi", category="framework"),
        CandidateSkill(skill_name="LangGraph", normalized_name="langgraph", category="ml_ai"),
    ]
    return profile


def _sample_job(method: str = "ats_api", platform: str = "Greenhouse") -> JobListing:
    return JobListing(
        id=uuid.uuid4(),
        external_job_id="gh-1",
        source_name="greenhouse",
        origin_platform=platform,
        company_name="Sarvam Vector Labs",
        title="AI Engineer",
        location="Bengaluru, India",
        employment_type="Full-time",
        description="Python FastAPI LangGraph",
        discovered_at=now_ist(),
        original_url="https://boards.greenhouse.io/sarvam/jobs/1",
        canonical_url="https://boards.greenhouse.io/sarvam/jobs/1",
        dedup_fingerprint="fp-1",
        application_method=method,
    )


def test_fabrication_guard_and_tailored_pdf_generation() -> None:
    assert_no_fabricated_facts(["Python", "LangGraph"], {"Python", "FastAPI", "LangGraph"})
    with pytest.raises(FabricationGuardError):
        assert_no_fabricated_facts(["Python", "Kubernetes"], {"Python", "FastAPI"})

    profile = _sample_profile()
    job = _sample_job()
    doc = generate_tailored_resume(profile, None, job, None)
    assert doc.pdf_bytes.startswith(b"%PDF-")
    assert "Aarav Sharma" in doc.content_text
    assert "Kubernetes" not in doc.content_text

    cover = generate_tailored_cover_letter(profile, job, None)
    assert cover.pdf_bytes.startswith(b"%PDF-")
    assert "Sarvam Vector Labs" in cover.content_text


def test_field_mapper_never_guesses_missing_sensitive_declarations() -> None:
    profile = _sample_profile(with_declarations=False)
    job = _sample_job()

    assert is_sensitive_question("What is your expected CTC?") is True
    assert is_sensitive_question("Why do you want to join?") is False

    fields, answers = map_application_fields(
        profile=profile,
        job=job,
        extra_questions=[
            {"field_name": "why_ai", "question_label": "Why AI?", "required": True},
            {"field_name": "custom_visa", "question_label": "Do you require visa sponsorship?", "required": True},
        ],
    )
    assert fields["first_name"] == "Aarav"
    assert fields["last_name"] == "Sharma"

    by_name = {a.field_name: a for a in answers}
    assert by_name["work_authorization"].needs_user_input is True
    assert by_name["work_authorization"].answer_value == ""
    assert by_name["why_ai"].source == "saved_qa"
    assert by_name["why_ai"].needs_user_input is False
    assert by_name["custom_visa"].is_sensitive is True
    assert by_name["custom_visa"].needs_user_input is True


def test_eligibility_checker_routes_manual_only_and_respects_kill_switch(db_session_factory) -> None:
    profile = _sample_profile(with_declarations=True)
    manual_job = _sample_job(method="manual_only", platform="LinkedIn")
    ats_job = _sample_job(method="ats_api", platform="Greenhouse")
    settings_paused = Settings(auto_apply_enabled=False, app_secret_key="x" * 32)
    settings_enabled = Settings(auto_apply_enabled=True, app_secret_key="x" * 32)

    _, answers = map_application_fields(profile, ats_job)

    with db_session_factory() as db:
        res_manual = evaluate_application_eligibility(
            db=db,
            settings=settings_enabled,
            profile=profile,
            active_resume=object(),  # type: ignore[arg-type]
            job=manual_job,
            answers=answers,
        )
        assert res_manual.eligible_for_auto_submit is False
        assert res_manual.recommended_status == "MANUAL_ACTION_REQUIRED"

        res_paused = evaluate_application_eligibility(
            db=db,
            settings=settings_paused,
            profile=profile,
            active_resume=object(),  # type: ignore[arg-type]
            job=ats_job,
            answers=answers,
        )
        assert res_paused.eligible_for_auto_submit is False
        assert res_paused.recommended_status == "PREPARED"

        res_ready = evaluate_application_eligibility(
            db=db,
            settings=settings_enabled,
            profile=profile,
            active_resume=object(),  # type: ignore[arg-type]
            job=ats_job,
            answers=answers,
        )
        assert res_ready.eligible_for_auto_submit is True
        assert res_ready.recommended_status == "READY_TO_SUBMIT"
