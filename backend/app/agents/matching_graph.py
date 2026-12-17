"""LangGraph Agent B: Resume-to-Job Matching & Shortlist Intelligence."""

from typing import Any, TypedDict
import uuid

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.models.candidate import CandidateProfile
from app.models.jobs import JobListing, JobMatch, JobPreference
from app.models.system import ApiUsage, SystemSetting
from app.services.llm import LLMProvider, get_llm_provider
from app.services.matching import (
    CandidateMatchContext,
    JobMatchContext,
    MatchEvaluationResult,
    MatchingWeights,
    evaluate_job_match,
)


class MatchingState(TypedDict, total=False):
    """State passed through Agent B matching nodes."""

    candidate_ctx: CandidateMatchContext
    profile_id: uuid.UUID
    weights: MatchingWeights
    jobs: list[JobListing]
    evaluations: list[tuple[JobListing, MatchEvaluationResult, bool]]
    llm_calls_used: int
    use_llm_enrichment: bool


def _load_weights(db: Session) -> MatchingWeights:
    setting = db.scalar(select(SystemSetting).limit(1))
    if setting is None:
        return MatchingWeights()
    return MatchingWeights(
        skills=setting.weight_skills,
        experience=setting.weight_experience,
        responsibilities=setting.weight_responsibilities,
        projects_domain=setting.weight_projects_domain,
        preferences=setting.weight_preferences,
    )


def run_matching_workflow(
    *,
    db: Session,
    settings: Settings,
    use_llm_enrichment: bool = False,
    llm_override: LLMProvider | None = None,
) -> dict[str, Any]:
    """Evaluate active job listings against the Candidate Vault via LangGraph Agent B."""
    profile = db.scalar(
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills), selectinload(CandidateProfile.resumes))
        .limit(1)
    )
    if profile is None:
        raise ValueError("Candidate profile is missing. Upload or save your Candidate Vault first.")

    active_resume = next((r for r in profile.resumes if r.is_active), None)
    pref = db.scalar(select(JobPreference).where(JobPreference.is_default.is_(True)).limit(1))

    candidate_ctx = CandidateMatchContext(
        years_of_experience=profile.years_of_experience,
        location=profile.location,
        skill_names={s.skill_name for s in profile.skills},
        resume_text=active_resume.extracted_text if active_resume else "",
        summary=profile.summary,
        experience_items=profile.experience_json,
        project_items=profile.projects_json,
        preferred_locations=pref.locations_json if pref else [],
        preferred_employment_types=pref.employment_types_json if pref else [],
        willing_to_relocate=profile.willing_to_relocate,
    )
    weights = _load_weights(db)
    jobs = list(
        db.scalars(
            select(JobListing)
            .where(JobListing.is_expired.is_(False))
            .order_by(JobListing.discovered_at.desc())
        ).all()
    )

    def deterministic_score_node(state: MatchingState) -> MatchingState:
        evaluated: list[tuple[JobListing, MatchEvaluationResult, bool]] = []
        for job in state["jobs"]:
            job_ctx = JobMatchContext(
                title=job.title,
                company_name=job.company_name,
                location=job.location,
                employment_type=job.employment_type,
                description=job.description,
                min_exp_years=job.min_exp_years,
                max_exp_years=job.max_exp_years,
                is_expired=job.is_expired,
            )
            res = evaluate_job_match(state["candidate_ctx"], job_ctx, state["weights"])
            evaluated.append((job, res, False))
        return {"evaluations": evaluated, "llm_calls_used": 0}

    def llm_shortlist_node(state: MatchingState) -> MatchingState:
        if not state.get("use_llm_enrichment"):
            return {}
        llm = llm_override or get_llm_provider(settings)
        if llm.provider_name == "mock":
            return {}

        sys_setting = db.scalar(select(SystemSetting).limit(1))
        if sys_setting and sys_setting.emergency_cost_stop:
            return {}

        cap = (
            min(settings.max_ai_evals_per_search, sys_setting.max_ai_evals_per_search)
            if sys_setting
            else settings.max_ai_evals_per_search
        )
        updated: list[tuple[JobListing, MatchEvaluationResult, bool]] = []
        used = 0

        # Prioritize highest-scoring shortlisted jobs within budget cap
        ranked = sorted(state["evaluations"], key=lambda item: item[1].total_score, reverse=True)
        for job, res, enriched in ranked:
            if used < cap and res.hard_filter_passed and res.total_score >= 70.0:
                prompt = (
                    f"Job: {job.title} at {job.company_name}\n"
                    f"Matched skills: {', '.join(res.matched_skills)}\n"
                    f"Missing skills: {', '.join(res.missing_skills)}\n"
                    f"Description snippet: {job.description[:1200]}\n"
                    "Write 2 concise factual sentences summarizing compatibility and key gap. "
                    "Do not state hiring probability or invent qualifications."
                )
                try:
                    llm_out = llm.generate_text(
                        prompt=prompt,
                        system_instruction="Summarize resume-job fit factually in 2 sentences.",
                    )
                    if llm_out.text.strip():
                        res.explanation = llm_out.text.strip()
                        enriched = True
                        used += 1
                        db.add(
                            ApiUsage(
                                provider=llm.provider_name,
                                operation="match_explanation",
                                request_count=1,
                                estimated_cost_usd=llm_out.estimated_cost_usd,
                                metadata_json={"job_id": str(job.id)},
                            )
                        )
                except Exception:
                    pass
            updated.append((job, res, enriched))

        return {"evaluations": updated, "llm_calls_used": used}

    def persist_matches_node(state: MatchingState) -> MatchingState:
        for job, res, llm_enriched in state["evaluations"]:
            existing = db.scalar(select(JobMatch).where(JobMatch.job_id == job.id))
            if existing is None:
                existing = JobMatch(job_id=job.id, profile_id=state["profile_id"])
                db.add(existing)

            existing.profile_id = state["profile_id"]
            existing.hard_filter_passed = res.hard_filter_passed
            existing.hard_filter_reasons_json = res.hard_filter_reasons
            existing.skills_score = res.skills_score
            existing.experience_score = res.experience_score
            existing.responsibilities_score = res.responsibilities_score
            existing.projects_domain_score = res.projects_domain_score
            existing.preferences_score = res.preferences_score
            existing.total_score = res.total_score
            existing.category = res.category
            existing.matched_skills_json = res.matched_skills
            existing.missing_skills_json = res.missing_skills
            existing.explanation = res.explanation
            existing.llm_enriched = llm_enriched
        db.commit()
        return {}

    builder = StateGraph(MatchingState)
    builder.add_node("deterministic_score", deterministic_score_node)
    builder.add_node("llm_shortlist", llm_shortlist_node)
    builder.add_node("persist_matches", persist_matches_node)

    builder.add_edge(START, "deterministic_score")
    builder.add_edge("deterministic_score", "llm_shortlist")
    builder.add_edge("llm_shortlist", "persist_matches")
    builder.add_edge("persist_matches", END)

    final_state = builder.compile().invoke(
        {
            "candidate_ctx": candidate_ctx,
            "profile_id": profile.id,
            "weights": weights,
            "jobs": jobs,
            "use_llm_enrichment": use_llm_enrichment,
        }
    )

    evals = final_state.get("evaluations", [])
    return {
        "evaluated_count": len(evals),
        "excellent_count": sum(1 for _, r, _ in evals if r.category == "Excellent"),
        "good_count": sum(1 for _, r, _ in evals if r.category == "Good"),
        "possible_count": sum(1 for _, r, _ in evals if r.category == "Possible"),
        "excluded_count": sum(1 for _, r, _ in evals if r.category == "Excluded"),
        "llm_calls_used": final_state.get("llm_calls_used", 0),
    }
