"""Deterministic-first weighted job compatibility scorer and hard-filter evaluator."""

from dataclasses import dataclass, field
import re
from typing import Any

from app.services.resume.parser import extract_skills_from_text

_STOPWORDS = {
    "and", "the", "with", "for", "from", "that", "this", "will", "have", "your",
    "you", "are", "our", "into", "using", "build", "work", "team", "role", "years",
    "experience", "ability", "strong", "skills", "required", "preferred", "across",
}

_DOMAIN_KEYWORDS = (
    "llm", "llms", "genai", "generative ai", "rag", "agent", "agents", "langgraph",
    "langchain", "nlp", "computer vision", "mlops", "fastapi", "pytorch", "tensorflow",
    "fintech", "saas", "healthcare", "ecommerce", "recommendation", "search", "cloud",
)

_TOKEN_RE = re.compile(r"[a-z][a-z0-9+#.-]{2,}")


@dataclass(frozen=True)
class MatchingWeights:
    """Configurable weighted scoring distribution (normalized to sum to 1.0)."""

    skills: float = 0.30
    experience: float = 0.25
    responsibilities: float = 0.20
    projects_domain: float = 0.15
    preferences: float = 0.10


@dataclass(frozen=True)
class CandidateMatchContext:
    """Flattened candidate qualifications read from the verified Candidate Vault."""

    years_of_experience: float
    location: str
    skill_names: set[str]
    resume_text: str
    summary: str
    experience_items: list[dict[str, Any]]
    project_items: list[dict[str, Any]]
    preferred_locations: list[str] = field(default_factory=list)
    preferred_employment_types: list[str] = field(default_factory=list)
    willing_to_relocate: bool | None = None


@dataclass(frozen=True)
class JobMatchContext:
    """Normalized job data evaluated against CandidateMatchContext."""

    title: str
    company_name: str
    location: str
    employment_type: str
    description: str
    min_exp_years: float | None
    max_exp_years: float | None
    is_expired: bool = False


@dataclass
class MatchEvaluationResult:
    """Complete hard-filter + weighted compatibility breakdown."""

    hard_filter_passed: bool
    hard_filter_reasons: list[str]
    skills_score: float
    experience_score: float
    responsibilities_score: float
    projects_domain_score: float
    preferences_score: float
    total_score: float
    category: str
    matched_skills: list[str]
    missing_skills: list[str]
    explanation: str


def categorize_score(total_score: float, hard_filter_passed: bool) -> str:
    """Map numeric compatibility score + hard-filter flag to category."""
    if not hard_filter_passed or total_score < 55.0:
        return "Excluded"
    if total_score >= 85.0:
        return "Excellent"
    if total_score >= 70.0:
        return "Good"
    return "Possible"


def evaluate_hard_filters(
    candidate: CandidateMatchContext,
    job: JobMatchContext,
) -> tuple[bool, list[str]]:
    """Evaluate mandatory eligibility rules separately from weighted compatibility."""
    reasons: list[str] = []

    if job.is_expired:
        reasons.append("Listing is marked expired.")

    if job.min_exp_years is not None and candidate.years_of_experience + 1.0 < job.min_exp_years:
        reasons.append(
            f"Requires at least {job.min_exp_years:g} yrs experience (profile has {candidate.years_of_experience:g} yrs)."
        )

    if job.max_exp_years is not None and candidate.years_of_experience - 2.0 > job.max_exp_years:
        reasons.append(
            f"Target cap is {job.max_exp_years:g} yrs experience (profile has {candidate.years_of_experience:g} yrs)."
        )

    if candidate.preferred_locations and job.location:
        loc_lower = job.location.lower()
        expanded_prefs: set[str] = set()
        for p in candidate.preferred_locations:
            low = p.strip().lower()
            if not low:
                continue
            expanded_prefs.add(low)
            if low == "bengaluru":
                expanded_prefs.add("bangalore")
            elif low == "bangalore":
                expanded_prefs.add("bengaluru")
            elif low == "mumbai":
                expanded_prefs.add("bombay")
            elif low == "remote":
                expanded_prefs.update({"remote", "worldwide", "anywhere", "global", "apac"})
            elif low == "india":
                expanded_prefs.update(
                    {"india", "bengaluru", "bangalore", "hyderabad", "chennai", "pune", "mumbai", "delhi", "ncr", "noida"}
                )
        matched_loc = any(p in loc_lower for p in expanded_prefs)
        if not matched_loc and not candidate.willing_to_relocate:
            reasons.append(f"Job location '{job.location}' is outside preferred locations.")

    if candidate.preferred_employment_types and job.employment_type:
        emp_norm = re.sub(r"[\s\-_]+", "", job.employment_type.lower())
        emp_ok = False
        for p in candidate.preferred_employment_types:
            p_norm = re.sub(r"[\s\-_]+", "", p.lower())
            if p_norm in emp_norm or emp_norm in p_norm:
                emp_ok = True
                break
            if p_norm == "contract" and "freelance" in emp_norm:
                emp_ok = True
                break
            if p_norm == "internship" and "intern" in emp_norm:
                emp_ok = True
                break
        if not emp_ok:
            reasons.append(f"Employment type '{job.employment_type}' does not match preferences.")

    return len(reasons) == 0, reasons


def _tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in _TOKEN_RE.findall((text or "").lower())
        if tok not in _STOPWORDS
    }


def _score_experience(candidate_years: float, job: JobMatchContext) -> float:
    title_lower = job.title.lower()
    if job.min_exp_years is not None and job.max_exp_years is not None:
        if job.min_exp_years <= candidate_years <= job.max_exp_years:
            return 100.0
        gap = min(
            abs(candidate_years - job.min_exp_years),
            abs(candidate_years - job.max_exp_years),
        )
        return max(15.0, round(100.0 - gap * 22.0, 1))

    if job.min_exp_years is not None:
        if candidate_years >= job.min_exp_years:
            return 95.0
        gap = job.min_exp_years - candidate_years
        return max(15.0, round(95.0 - gap * 25.0, 1))

    # Seniority heuristic when numeric range is absent
    if any(word in title_lower for word in ("principal", "staff", "lead", "architect")) and candidate_years < 4.0:
        return 50.0
    if "senior" in title_lower and candidate_years < 2.5:
        return 60.0
    if "intern" in title_lower and candidate_years > 2.0:
        return 45.0
    return 80.0


def _score_preferences(candidate: CandidateMatchContext, job: JobMatchContext) -> float:
    score = 50.0
    loc_lower = (job.location or "").lower()
    if candidate.preferred_locations:
        if any(p.lower() in loc_lower for p in candidate.preferred_locations):
            score += 35.0
        elif "remote" in loc_lower:
            score += 25.0
        elif candidate.willing_to_relocate:
            score += 15.0
    else:
        score += 25.0

    if candidate.preferred_employment_types and job.employment_type:
        emp_lower = job.employment_type.lower()
        if any(p.lower() in emp_lower or emp_lower in p.lower() for p in candidate.preferred_employment_types):
            score += 15.0
    else:
        score += 15.0

    return min(100.0, score)


def evaluate_job_match(
    candidate: CandidateMatchContext,
    job: JobMatchContext,
    weights: MatchingWeights | None = None,
) -> MatchEvaluationResult:
    """Compute hard filters, 5 weighted dimensions, skill gaps, and compatibility summary."""
    w = weights or MatchingWeights()
    hard_ok, hard_reasons = evaluate_hard_filters(candidate, job)

    job_full_text = f"{job.title}\n{job.description}"
    job_skills = extract_skills_from_text(job_full_text)
    candidate_text_lower = f"{candidate.resume_text}\n{candidate.summary}".lower()
    candidate_skills_lower = {s.lower() for s in candidate.skill_names}

    matched_skills: list[str] = []
    missing_skills: list[str] = []
    for sk in job_skills:
        name = sk["skill_name"]
        norm = sk["normalized_name"]
        if norm in candidate_skills_lower or re.search(rf"(?<![a-z0-9]){re.escape(norm)}(?![a-z0-9])", candidate_text_lower):
            matched_skills.append(name)
        else:
            missing_skills.append(name)

    if job_skills:
        skills_score = round((len(matched_skills) / len(job_skills)) * 100.0, 1)
    else:
        # Role title/general Python overlap fallback when JD omits standard keywords
        skills_score = 70.0 if candidate_skills_lower else 40.0

    experience_score = _score_experience(candidate.years_of_experience, job)

    exp_text = " ".join(str(item.get("summary", "")) for item in candidate.experience_items)
    candidate_resp_tokens = _tokenize(f"{candidate.summary} {exp_text} {candidate.resume_text}")
    job_resp_tokens = _tokenize(job.description)
    if job_resp_tokens:
        overlap = len(candidate_resp_tokens & job_resp_tokens) / min(len(job_resp_tokens), 45)
        responsibilities_score = round(min(100.0, max(20.0, overlap * 100.0)), 1)
    else:
        responsibilities_score = 60.0

    proj_text = " ".join(str(item.get("summary", "")) for item in candidate.project_items)
    cand_domain_src = f"{proj_text} {candidate.summary} {candidate.resume_text}".lower()
    job_domain_hits = [kw for kw in _DOMAIN_KEYWORDS if kw in job_full_text.lower()]
    if job_domain_hits:
        matched_domains = sum(1 for kw in job_domain_hits if kw in cand_domain_src)
        projects_domain_score = round((matched_domains / len(job_domain_hits)) * 100.0, 1)
    else:
        projects_domain_score = 70.0

    preferences_score = _score_preferences(candidate, job)

    total_score = round(
        skills_score * w.skills
        + experience_score * w.experience
        + responsibilities_score * w.responsibilities
        + projects_domain_score * w.projects_domain
        + preferences_score * w.preferences,
        1,
    )

    category = categorize_score(total_score, hard_ok)

    parts = [
        f"Compatibility score {total_score:.1f}/100 ({category}).",
        f"Matched {len(matched_skills)} of {len(job_skills)} identified technical skills"
        + (f" ({', '.join(matched_skills[:6])})." if matched_skills else "."),
    ]
    if missing_skills:
        parts.append(f"Skill gaps noted: {', '.join(missing_skills[:6])}.")
    if not hard_ok:
        parts.append("Hard filter failed: " + "; ".join(hard_reasons))
    parts.append("Note: Score measures resume-to-role alignment, not hiring probability.")

    return MatchEvaluationResult(
        hard_filter_passed=hard_ok,
        hard_filter_reasons=hard_reasons,
        skills_score=skills_score,
        experience_score=experience_score,
        responsibilities_score=responsibilities_score,
        projects_domain_score=projects_domain_score,
        preferences_score=preferences_score,
        total_score=total_score,
        category=category,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        explanation=" ".join(parts),
    )
