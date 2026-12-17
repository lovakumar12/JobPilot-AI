"""Unit tests for deterministic hard filters, weighted scoring, and categorization."""

from app.services.matching import (
    CandidateMatchContext,
    JobMatchContext,
    MatchingWeights,
    categorize_score,
    evaluate_job_match,
)


def test_weighted_scoring_strong_match_and_skill_gaps() -> None:
    candidate = CandidateMatchContext(
        years_of_experience=3.5,
        location="Bengaluru, India",
        skill_names={"Python", "FastAPI", "LangGraph", "PostgreSQL", "Docker"},
        resume_text="Built production RAG and LLM agent workflows with Python, FastAPI, LangGraph, PostgreSQL, Docker.",
        summary="AI Engineer with 3.5 years experience building GenAI and RAG services.",
        experience_items=[{"summary": "Developed multi-agent LLM APIs and PostgreSQL pipelines."}],
        project_items=[{"summary": "Production RAG assistant using LangGraph and FastAPI."}],
        preferred_locations=["Bengaluru", "Remote"],
        preferred_employment_types=["Full-time"],
    )

    job = JobMatchContext(
        title="AI Engineer",
        company_name="Sarvam Vector Labs",
        location="Bengaluru, India",
        employment_type="Full-time",
        description="Looking for 2-5 years experience in Python, FastAPI, LangGraph, PostgreSQL, RAG, and Kubernetes.",
        min_exp_years=2.0,
        max_exp_years=5.0,
    )

    res = evaluate_job_match(candidate, job)
    assert res.hard_filter_passed is True
    assert res.total_score >= 70.0
    assert res.category in {"Good", "Excellent"}
    assert {"Python", "FastAPI", "LangGraph", "PostgreSQL", "RAG"}.issubset(set(res.matched_skills))
    assert "Kubernetes" in res.missing_skills
    assert "not hiring probability" in res.explanation.lower()


def test_hard_filter_excludes_underexperienced_candidate() -> None:
    candidate = CandidateMatchContext(
        years_of_experience=1.0,
        location="Pune, India",
        skill_names={"Python", "FastAPI"},
        resume_text="Python FastAPI backend developer",
        summary="1 year experience",
        experience_items=[],
        project_items=[],
        preferred_locations=["Bengaluru"],
        preferred_employment_types=["Full-time"],
        willing_to_relocate=False,
    )
    job = JobMatchContext(
        title="Principal AI Architect",
        company_name="BigCorp",
        location="Hyderabad, India",
        employment_type="Full-time",
        description="Requires 8-12 years experience in Python, PyTorch, Kubernetes.",
        min_exp_years=8.0,
        max_exp_years=12.0,
    )

    res = evaluate_job_match(candidate, job)
    assert res.hard_filter_passed is False
    assert res.category == "Excluded"
    assert len(res.hard_filter_reasons) >= 2


def test_categorize_thresholds_and_custom_weights() -> None:
    assert categorize_score(88.0, True) == "Excellent"
    assert categorize_score(74.0, True) == "Good"
    assert categorize_score(60.0, True) == "Possible"
    assert categorize_score(50.0, True) == "Excluded"
    assert categorize_score(92.0, False) == "Excluded"

    weights = MatchingWeights(
        skills=0.50,
        experience=0.20,
        responsibilities=0.10,
        projects_domain=0.10,
        preferences=0.10,
    )
    assert abs(
        weights.skills
        + weights.experience
        + weights.responsibilities
        + weights.projects_domain
        + weights.preferences
        - 1.0
    ) < 1e-6
