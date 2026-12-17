"""Application eligibility checker enforcing safety, duplicate, and platform rules."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.applications import Application
from app.models.candidate import CandidateProfile, Resume
from app.models.jobs import JobListing
from app.models.system import SystemSetting
from app.services.apply.field_mapper import MappedAnswerItem
from app.services.discovery.date_utils import IST


@dataclass
class EligibilityResult:
    """Outcome of pre-submission eligibility verification."""

    eligible_for_auto_submit: bool
    recommended_status: str
    reasons: list[str]
    blocker_reason: str


def check_duplicate_application(
    db: Session,
    job: JobListing,
    exclude_application_id=None,
) -> Application | None:
    """Detect prior applications for the same job ID, canonical URL, or dedup fingerprint."""
    stmt = (
        select(Application)
        .join(JobListing, JobListing.id == Application.job_id)
        .where(
            (Application.job_id == job.id)
            | (JobListing.canonical_url == job.canonical_url)
            | (JobListing.dedup_fingerprint == job.dedup_fingerprint)
        )
    )
    if exclude_application_id is not None:
        stmt = stmt.where(Application.id != exclude_application_id)
    return db.scalar(stmt.limit(1))


def count_submitted_today_ist(db: Session) -> int:
    """Count automatic/confirmed submissions made on the current Asia/Kolkata calendar date."""
    now_ist_dt = datetime.now(IST)
    start_ist = now_ist_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    end_ist = start_ist + timedelta(days=1)
    return (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.submitted_at >= start_ist,
                Application.submitted_at < end_ist,
                Application.status.in_(["SUBMITTED", "CONFIRMED"]),
            )
        )
        or 0
    )


def evaluate_application_eligibility(
    *,
    db: Session,
    settings: Settings,
    profile: CandidateProfile,
    active_resume: Resume | None,
    job: JobListing,
    answers: list[MappedAnswerItem],
    exclude_application_id=None,
) -> EligibilityResult:
    """Evaluate all safety and authorization rules before marking READY_TO_SUBMIT."""
    reasons: list[str] = []

    if not profile.is_verified:
        reasons.append("Candidate Vault profile must be verified before auto-submission.")
    if active_resume is None:
        reasons.append("No active resume PDF is saved in the Candidate Vault.")
    if job.is_expired:
        reasons.append("Job listing is expired.")

    dup = check_duplicate_application(db, job, exclude_application_id=exclude_application_id)
    if dup is not None:
        reasons.append(f"Duplicate application detected (existing status: {dup.status}).")

    missing_items = [a.question_label for a in answers if a.needs_user_input]
    if missing_items:
        reasons.append(f"Missing required candidate input: {', '.join(missing_items)}.")

    if job.application_method == "manual_only":
        reasons.append(
            f"Platform '{job.origin_platform}' requires manual login/submission (no authorized auto-apply)."
        )

    # Check kill switch & daily cap
    sys_setting = db.scalar(select(SystemSetting).limit(1))
    auto_enabled = sys_setting.auto_apply_enabled if sys_setting else settings.auto_apply_enabled
    daily_limit = (
        min(settings.daily_application_limit, sys_setting.daily_application_limit)
        if sys_setting
        else settings.daily_application_limit
    )
    submitted_today = count_submitted_today_ist(db)

    if job.application_method == "manual_only" or missing_items:
        return EligibilityResult(
            eligible_for_auto_submit=False,
            recommended_status="MANUAL_ACTION_REQUIRED",
            reasons=reasons,
            blocker_reason="; ".join(reasons),
        )

    if reasons:
        return EligibilityResult(
            eligible_for_auto_submit=False,
            recommended_status="PREPARED",
            reasons=reasons,
            blocker_reason="; ".join(reasons),
        )

    if not auto_enabled:
        pause_msg = "Auto-apply is currently paused; packet is prepared for review."
        return EligibilityResult(
            eligible_for_auto_submit=False,
            recommended_status="PREPARED",
            reasons=[pause_msg],
            blocker_reason="",
        )

    if submitted_today >= daily_limit:
        cap_msg = f"Daily application limit ({daily_limit}) reached; packet queued as PREPARED."
        return EligibilityResult(
            eligible_for_auto_submit=False,
            recommended_status="PREPARED",
            reasons=[cap_msg],
            blocker_reason="",
        )

    return EligibilityResult(
        eligible_for_auto_submit=True,
        recommended_status="READY_TO_SUBMIT",
        reasons=["All authorized submission eligibility checks passed."],
        blocker_reason="",
    )
