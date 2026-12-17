"""Application form-field and non-sensitive Q&A mapper."""

from dataclasses import dataclass

from app.models.candidate import CandidateProfile
from app.models.jobs import JobListing
from app.services.llm import LLMProvider

_SENSITIVE_KEYWORDS = (
    "salary",
    "compensation",
    "ctc",
    "notice",
    "visa",
    "sponsorship",
    "authorization",
    "relocate",
    "relocation",
    "criminal",
    "felony",
    "disability",
    "veteran",
    "gender",
    "race",
    "ethnicity",
)


@dataclass
class MappedAnswerItem:
    """Normalized application field or question answer with provenance."""

    field_name: str
    question_label: str
    answer_value: str
    source: str  # candidate_vault | saved_qa | llm_non_sensitive | missing
    is_sensitive: bool = False
    needs_user_input: bool = False


def is_sensitive_question(label: str) -> bool:
    """Detect sensitive declarations that must never be guessed or LLM-fabricated."""
    lower = (label or "").lower()
    return any(kw in lower for kw in _SENSITIVE_KEYWORDS)


def split_full_name(full_name: str) -> tuple[str, str]:
    """Split full name into (first_name, last_name)."""
    parts = [p for p in (full_name or "").strip().split() if p]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def map_application_fields(
    profile: CandidateProfile,
    job: JobListing,
    cover_letter_text: str = "",
    extra_questions: list[dict[str, str]] | None = None,
    llm_provider: LLMProvider | None = None,
    allow_llm_for_open_questions: bool = False,
) -> tuple[dict[str, str], list[MappedAnswerItem]]:
    """Map verified Candidate Vault details and declarations to standard + custom fields.

    Never guesses sensitive declarations (work authorization, notice period,
    expected salary, relocation willingness). Missing required declarations are
    flagged with needs_user_input=True.
    """
    first_name, last_name = split_full_name(profile.full_name)
    relocate_str = (
        "Yes"
        if profile.willing_to_relocate is True
        else ("No" if profile.willing_to_relocate is False else "")
    )

    standard_fields: dict[str, str] = {
        "full_name": profile.full_name or "",
        "first_name": first_name,
        "last_name": last_name,
        "email": profile.email or "",
        "phone": profile.phone or "",
        "location": profile.location or "",
        "years_of_experience": f"{profile.years_of_experience:g}",
        "linkedin_url": profile.linkedin_url or "",
        "github_url": profile.github_url or "",
        "portfolio_url": profile.portfolio_url or "",
        "work_authorization": profile.work_authorization or "",
        "notice_period": profile.notice_period or "",
        "expected_salary": profile.expected_salary_text or "",
        "willing_to_relocate": relocate_str,
        "cover_letter": cover_letter_text,
    }

    answers: list[MappedAnswerItem] = [
        MappedAnswerItem(
            field_name="full_name",
            question_label="Full Name",
            answer_value=profile.full_name,
            source="candidate_vault" if profile.full_name else "missing",
            needs_user_input=not bool(profile.full_name.strip()),
        ),
        MappedAnswerItem(
            field_name="email",
            question_label="Email Address",
            answer_value=profile.email,
            source="candidate_vault" if profile.email else "missing",
            needs_user_input=not bool(profile.email.strip()),
        ),
        MappedAnswerItem(
            field_name="phone",
            question_label="Phone Number",
            answer_value=profile.phone,
            source="candidate_vault" if profile.phone else "missing",
            needs_user_input=not bool(profile.phone.strip()),
        ),
        MappedAnswerItem(
            field_name="work_authorization",
            question_label="Work Authorization / Visa Status",
            answer_value=profile.work_authorization,
            source="candidate_vault" if profile.work_authorization else "missing",
            is_sensitive=True,
            needs_user_input=not bool(profile.work_authorization.strip()),
        ),
        MappedAnswerItem(
            field_name="notice_period",
            question_label="Notice Period",
            answer_value=profile.notice_period,
            source="candidate_vault" if profile.notice_period else "missing",
            is_sensitive=True,
            needs_user_input=not bool(profile.notice_period.strip()),
        ),
        MappedAnswerItem(
            field_name="willing_to_relocate",
            question_label="Willing to Relocate",
            answer_value=relocate_str,
            source="candidate_vault" if relocate_str else "missing",
            is_sensitive=True,
            needs_user_input=not bool(relocate_str),
        ),
        MappedAnswerItem(
            field_name="expected_salary",
            question_label="Expected Compensation",
            answer_value=profile.expected_salary_text,
            source="candidate_vault" if profile.expected_salary_text else "missing",
            is_sensitive=True,
            needs_user_input=False,  # Optional unless employer form explicitly asks
        ),
    ]

    saved_qa = {k.lower(): v for k, v in (profile.common_answers_json or {}).items()}
    for q in extra_questions or []:
        f_name = str(q.get("field_name") or "custom_question").strip()
        label = str(q.get("question_label") or f_name).strip()
        required = bool(q.get("required", True))
        sensitive = is_sensitive_question(label)

        matched_answer = saved_qa.get(label.lower()) or saved_qa.get(f_name.lower()) or ""
        if matched_answer:
            answers.append(
                MappedAnswerItem(
                    field_name=f_name,
                    question_label=label,
                    answer_value=matched_answer,
                    source="saved_qa",
                    is_sensitive=sensitive,
                    needs_user_input=False,
                )
            )
            continue

        if (
            not sensitive
            and allow_llm_for_open_questions
            and llm_provider is not None
            and llm_provider.provider_name != "mock"
        ):
            prompt = (
                f"Answer this non-sensitive job application question for {job.title} at {job.company_name} "
                f"using ONLY verified facts ({profile.years_of_experience:g} yrs exp, summary: {profile.summary[:400]}):\n"
                f"Question: {label}"
            )
            try:
                resp = llm_provider.generate_text(
                    prompt=prompt,
                    system_instruction="Answer concisely and truthfully without fabricating claims.",
                )
                if resp.text.strip():
                    answers.append(
                        MappedAnswerItem(
                            field_name=f_name,
                            question_label=label,
                            answer_value=resp.text.strip(),
                            source="llm_non_sensitive",
                            is_sensitive=False,
                            needs_user_input=False,
                        )
                    )
                    continue
            except Exception:
                pass

        answers.append(
            MappedAnswerItem(
                field_name=f_name,
                question_label=label,
                answer_value="",
                source="missing",
                is_sensitive=sensitive,
                needs_user_input=required,
            )
        )

    return standard_fields, answers
