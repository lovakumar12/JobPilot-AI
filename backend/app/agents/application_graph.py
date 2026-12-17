"""LangGraph Agent C: Authorized Auto-Apply & Playwright Public Form-Filler."""

from datetime import UTC, datetime
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.models.applications import Application, ApplicationLog, TailoredDocument
from app.models.candidate import CandidateProfile
from app.models.jobs import JobListing
from app.services.apply import (
    GreenhouseSubmitter,
    LeverSubmitter,
    MappedAnswerItem,
    MockATSSubmitter,
    PlaywrightFormFiller,
    SubmissionOutcome,
    evaluate_application_eligibility,
)
from app.services.storage import get_storage_provider


class ApplicationAgentState(TypedDict, total=False):
    """Typed state passed through Agent C submission nodes."""

    application: Application
    job: JobListing
    profile: CandidateProfile
    resume_filename: str
    resume_bytes: bytes
    eligible: bool
    outcome: SubmissionOutcome


def run_application_submission(
    *,
    db: Session,
    settings: Settings,
    application_id,
    playwright_filler: PlaywrightFormFiller | None = None,
) -> Application:
    """Execute LangGraph Agent C on a prepared Application packet."""
    app_row = db.scalar(
        select(Application)
        .where(Application.id == application_id)
        .options(selectinload(Application.answers))
    )
    if app_row is None:
        raise ValueError("Application not found.")

    if app_row.status in {"SUBMITTED", "CONFIRMED"}:
        return app_row

    job = db.scalar(select(JobListing).where(JobListing.id == app_row.job_id))
    profile = db.scalar(
        select(CandidateProfile)
        .where(CandidateProfile.id == app_row.profile_id)
        .options(selectinload(CandidateProfile.resumes))
    )
    if job is None or profile is None:
        raise ValueError("Linked job or candidate profile is missing.")

    active_resume = next((r for r in profile.resumes if r.is_active), None)
    storage = get_storage_provider(settings)

    resume_bytes = b""
    resume_filename = "resume.pdf"
    if app_row.tailored_resume_id:
        tailored = db.scalar(
            select(TailoredDocument).where(TailoredDocument.id == app_row.tailored_resume_id)
        )
        if tailored:
            resume_bytes = storage.read_bytes(tailored.storage_key)
            resume_filename = f"{profile.full_name or 'candidate'}_resume.pdf".replace(" ", "_")
    elif active_resume:
        resume_bytes = storage.read_bytes(active_resume.storage_key)
        resume_filename = active_resume.original_filename

    def eligibility_gate_node(state: ApplicationAgentState) -> ApplicationAgentState:
        answer_items = [
            MappedAnswerItem(
                field_name=a.field_name,
                question_label=a.question_label,
                answer_value=a.answer_value,
                source=a.source,
                is_sensitive=a.is_sensitive,
                needs_user_input=a.needs_user_input,
            )
            for a in state["application"].answers
        ]
        elig = evaluate_application_eligibility(
            db=db,
            settings=settings,
            profile=state["profile"],
            active_resume=active_resume,
            job=state["job"],
            answers=answer_items,
            exclude_application_id=state["application"].id,
        )
        state["application"].eligibility_passed = elig.eligible_for_auto_submit
        state["application"].eligibility_reasons_json = elig.reasons

        if not elig.eligible_for_auto_submit:
            return {
                "eligible": False,
                "outcome": SubmissionOutcome(
                    status=elig.recommended_status,
                    blocker_reason=elig.blocker_reason,
                    message="; ".join(elig.reasons),
                ),
            }
        return {"eligible": True}

    def execute_submission_node(state: ApplicationAgentState) -> ApplicationAgentState:
        if not state.get("eligible"):
            return {}

        target_job = state["job"]
        fields = dict(state["application"].mapped_fields_json or {})
        saved_qa = dict(state["profile"].common_answers_json or {})

        if target_job.is_mock and settings.enable_mock_ats_submit:
            outcome = MockATSSubmitter().submit(
                job_title=target_job.title,
                company_name=target_job.company_name,
            )
            return {"outcome": outcome}

        url_lower = target_job.original_url.lower()
        if target_job.application_method == "ats_api":
            if "greenhouse.io" in url_lower and settings.greenhouse_api_key:
                outcome = GreenhouseSubmitter(settings.greenhouse_api_key).submit(
                    job_url=target_job.original_url,
                    mapped_fields=fields,
                    resume_filename=state["resume_filename"],
                    resume_bytes=state["resume_bytes"],
                )
                return {"outcome": outcome}
            if "lever.co" in url_lower and settings.lever_api_key:
                outcome = LeverSubmitter(settings.lever_api_key).submit(
                    job_url=target_job.original_url,
                    mapped_fields=fields,
                    resume_filename=state["resume_filename"],
                    resume_bytes=state["resume_bytes"],
                )
                return {"outcome": outcome}

        # Tier 2: Permitted Playwright public form filler
        if settings.playwright_autofill_enabled and target_job.application_method in {
            "ats_api",
            "public_form",
        }:
            filler = playwright_filler or PlaywrightFormFiller(
                headless=settings.playwright_headless
            )
            outcome = filler.submit_form(
                job_url=target_job.original_url,
                mapped_fields=fields,
                saved_qa=saved_qa,
                resume_filename=state["resume_filename"],
                resume_bytes=state["resume_bytes"],
            )
            return {"outcome": outcome}

        return {
            "outcome": SubmissionOutcome(
                status="MANUAL_ACTION_REQUIRED",
                blocker_reason="No authorized automated submission route enabled for this job.",
            )
        }

    def persist_outcome_node(state: ApplicationAgentState) -> ApplicationAgentState:
        outcome = state["outcome"]
        row = state["application"]
        row.status = outcome.status
        if outcome.blocker_reason:
            row.blocker_reason = outcome.blocker_reason
        elif outcome.status in {"SUBMITTED", "CONFIRMED"}:
            row.blocker_reason = ""

        if outcome.status in {"SUBMITTED", "CONFIRMED"} and outcome.confirmation_ref:
            row.confirmation_ref = outcome.confirmation_ref
            row.submitted_at = datetime.now(UTC)

        level = (
            "info"
            if outcome.status in {"SUBMITTED", "CONFIRMED", "PREPARED"}
            else ("warning" if outcome.status == "MANUAL_ACTION_REQUIRED" else "error")
        )
        db.add(
            ApplicationLog(
                application_id=row.id,
                stage="auto_apply_submit",
                level=level,
                message=outcome.message or outcome.blocker_reason or f"Status set to {outcome.status}.",
                details_json=outcome.details,
            )
        )
        db.commit()
        db.refresh(row)
        return {}

    builder = StateGraph(ApplicationAgentState)
    builder.add_node("eligibility_gate", eligibility_gate_node)
    builder.add_node("execute_submission", execute_submission_node)
    builder.add_node("persist_outcome", persist_outcome_node)

    builder.add_edge(START, "eligibility_gate")
    builder.add_edge("eligibility_gate", "execute_submission")
    builder.add_edge("execute_submission", "persist_outcome")
    builder.add_edge("persist_outcome", END)

    builder.compile().invoke(
        {
            "application": app_row,
            "job": job,
            "profile": profile,
            "resume_filename": resume_filename,
            "resume_bytes": resume_bytes,
        }
    )
    return app_row
