"""Factual resume customizer, PDF renderer, and tailored cover letter generator."""

from dataclasses import dataclass
from typing import Any

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from app.models.candidate import CandidateProfile, Resume
from app.models.jobs import JobListing, JobMatch
from app.services.llm import LLMProvider


class FabricationGuardError(ValueError):
    """Raised if generated resume content attempts to introduce unverified skills."""


@dataclass
class GeneratedDocumentPayload:
    """Output of factual resume customization or cover letter generation."""

    doc_type: str
    content_text: str
    pdf_bytes: bytes
    structured_json: dict[str, Any]
    llm_generated: bool = False


def _latin1_safe(text: str) -> str:
    """Normalize common Unicode punctuation so built-in PDF Helvetica renders cleanly."""
    replacements = {
        "\u2013": "-",
        "\u2014": "-",
        "\u2022": "*",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u20b9": "INR ",
    }
    out = text or ""
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    return out.encode("latin-1", errors="replace").decode("latin-1")


def render_text_to_pdf(title: str, body_lines: list[str]) -> bytes:
    """Render clean, ATS-readable PDF bytes using fpdf2."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.multi_cell(pdf.epw, 8, _latin1_safe(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(2)

    pdf.set_font("Helvetica", "", 10.5)
    for line in body_lines:
        clean = _latin1_safe(line)
        if not clean.strip():
            pdf.ln(3)
            continue
        pdf.set_x(pdf.l_margin)
        if clean.startswith("## "):
            pdf.ln(2)
            pdf.set_font("Helvetica", "B", 11.5)
            pdf.multi_cell(pdf.epw, 6.5, clean[3:].strip(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_font("Helvetica", "", 10.5)
        else:
            pdf.multi_cell(pdf.epw, 5.5, clean, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return bytes(pdf.output())


def assert_no_fabricated_facts(
    tailored_skills: list[str],
    verified_skills: set[str],
) -> None:
    """Verify tailored resume skills are strictly a subset of verified candidate skills."""
    verified_norm = {s.strip().lower() for s in verified_skills if s.strip()}
    for skill in tailored_skills:
        if skill.strip().lower() not in verified_norm:
            raise FabricationGuardError(
                f"Blocked unverified skill '{skill}' from being added to tailored resume."
            )


def generate_tailored_resume(
    profile: CandidateProfile,
    base_resume: Resume | None,
    job: JobListing,
    match: JobMatch | None,
) -> GeneratedDocumentPayload:
    """Create a job-aligned resume prioritizing matched verified skills without fabrication."""
    verified_skills = [s.skill_name for s in profile.skills]
    verified_set = {s.lower() for s in verified_skills}

    matched_priority = [
        s for s in (match.matched_skills_json if match else []) if s.lower() in verified_set
    ]
    matched_lower = {s.lower() for s in matched_priority}
    remaining_verified = [s for s in verified_skills if s.lower() not in matched_lower]
    ordered_skills = matched_priority + remaining_verified

    assert_no_fabricated_facts(ordered_skills, set(verified_skills))

    contact_parts = [p for p in (profile.email, profile.phone, profile.location) if p]
    links = [u for u in (profile.linkedin_url, profile.github_url, profile.portfolio_url) if u]

    lines: list[str] = [
        " | ".join(contact_parts) if contact_parts else "",
        " | ".join(links) if links else "",
        "",
        "## TARGET ROLE ALIGNMENT",
        f"Target Position: {job.title} at {job.company_name}",
        f"Verified Experience: {profile.years_of_experience:g} years"
        + (f" | {profile.headline}" if profile.headline else ""),
        "",
        "## PROFESSIONAL SUMMARY",
        profile.summary or (base_resume.extracted_text[:600] if base_resume else ""),
        "",
        "## VERIFIED TECHNICAL SKILLS",
        ", ".join(ordered_skills) if ordered_skills else "See experience section below.",
        "",
        "## VERIFIED EXPERIENCE",
    ]

    if profile.experience_json:
        for item in profile.experience_json:
            summary = str(item.get("summary") or item).strip()
            if summary:
                lines.append(f"- {summary}")
    elif base_resume and base_resume.extracted_text:
        lines.append(base_resume.extracted_text[:1800])

    if profile.projects_json:
        lines.extend(["", "## VERIFIED PROJECTS"])
        for proj in profile.projects_json:
            summary = str(proj.get("summary") or proj).strip()
            if summary:
                lines.append(f"- {summary}")

    if profile.education_json:
        lines.extend(["", "## EDUCATION"])
        for edu in profile.education_json:
            summary = str(edu.get("summary") or edu).strip()
            if summary:
                lines.append(f"- {summary}")

    header_title = profile.full_name or "Candidate Resume"
    content_text = "\n".join([header_title, *lines]).strip()
    pdf_bytes = render_text_to_pdf(header_title, lines)

    return GeneratedDocumentPayload(
        doc_type="tailored_resume",
        content_text=content_text,
        pdf_bytes=pdf_bytes,
        structured_json={
            "ordered_skills": ordered_skills,
            "matched_skills_highlighted": matched_priority,
            "years_of_experience": profile.years_of_experience,
            "base_resume_id": str(base_resume.id) if base_resume else None,
        },
        llm_generated=False,
    )


def generate_tailored_cover_letter(
    profile: CandidateProfile,
    job: JobListing,
    match: JobMatch | None,
    llm_provider: LLMProvider | None = None,
    use_llm: bool = False,
) -> GeneratedDocumentPayload:
    """Generate a factual cover letter using saved template/vault facts (and optional LLM)."""
    matched_skills = [
        s
        for s in (match.matched_skills_json if match else [])
        if s.lower() in {sk.skill_name.lower() for sk in profile.skills}
    ]
    skills_phrase = (
        ", ".join(matched_skills[:5])
        if matched_skills
        else ", ".join(s.skill_name for s in profile.skills[:5])
    )

    default_cover = (profile.default_cover_letter or "").strip()
    summary_text = (profile.summary or "").strip()

    if default_cover:
        letter_text = (
            f"Dear {job.company_name} Hiring Team,\n\n"
            f"I am applying for the {job.title} role at {job.company_name}.\n\n"
            f"{default_cover}\n\n"
            + (f"Relevant verified skills: {skills_phrase}.\n\n" if skills_phrase else "")
            + f"Sincerely,\n{profile.full_name or 'Candidate'}"
        )
    else:
        exp_text = f"{profile.years_of_experience:g} years of experience"
        letter_text = (
            f"Dear {job.company_name} Hiring Team,\n\n"
            f"I am writing to express my interest in the {job.title} position at {job.company_name}. "
            f"With {exp_text}"
            + (f" in {skills_phrase}" if skills_phrase else "")
            + ", I bring verified hands-on experience aligned with your engineering requirements.\n\n"
            + (f"{summary_text}\n\n" if summary_text else "")
            + f"Thank you for considering my application.\n\nSincerely,\n{profile.full_name or 'Candidate'}"
        )

    llm_used = False
    if use_llm and llm_provider is not None and llm_provider.provider_name != "mock":
        prompt = (
            f"Polish this cover letter for {job.title} at {job.company_name}. "
            f"Keep ONLY these verified facts: {profile.years_of_experience:g} years experience, "
            f"skills [{skills_phrase}]. Do NOT invent projects, employers, or skills.\n\n{letter_text}"
        )
        try:
            resp = llm_provider.generate_text(
                prompt=prompt,
                system_instruction="Refine cover letter tone while preserving strict factual accuracy.",
            )
            if resp.text.strip():
                letter_text = resp.text.strip()
                llm_used = True
        except Exception:
            pass

    title = f"Cover Letter - {job.title} at {job.company_name}"
    pdf_bytes = render_text_to_pdf(title, letter_text.splitlines())

    return GeneratedDocumentPayload(
        doc_type="cover_letter",
        content_text=letter_text,
        pdf_bytes=pdf_bytes,
        structured_json={
            "company_name": job.company_name,
            "job_title": job.title,
            "highlighted_skills": matched_skills[:5],
        },
        llm_generated=llm_used,
    )
