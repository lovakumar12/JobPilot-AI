"""PDF validation, text extraction, and deterministic-first resume parsing."""

from dataclasses import dataclass, field
import hashlib
from io import BytesIO
from pathlib import Path
import re
from typing import Any

from pypdf import PdfReader

from app.services.llm.provider import LLMProvider

PDF_MAGIC_HEADER = b"%PDF-"

SKILL_TAXONOMY: dict[str, tuple[str, list[str]]] = {
    "Python": ("language", ["python"]),
    "SQL": ("database", ["sql", "t-sql", "pl/sql"]),
    "PostgreSQL": ("database", ["postgresql", "postgres"]),
    "MySQL": ("database", ["mysql"]),
    "MongoDB": ("database", ["mongodb", "mongo"]),
    "Redis": ("database", ["redis"]),
    "FastAPI": ("framework", ["fastapi"]),
    "Django": ("framework", ["django"]),
    "Flask": ("framework", ["flask"]),
    "PyTorch": ("ml_ai", ["pytorch", "torch"]),
    "TensorFlow": ("ml_ai", ["tensorflow", "keras"]),
    "Scikit-Learn": ("ml_ai", ["scikit-learn", "sklearn"]),
    "Pandas": ("ml_ai", ["pandas"]),
    "NumPy": ("ml_ai", ["numpy"]),
    "LangChain": ("ml_ai", ["langchain"]),
    "LangGraph": ("ml_ai", ["langgraph"]),
    "Hugging Face": ("ml_ai", ["hugging face", "huggingface", "transformers"]),
    "RAG": ("ml_ai", ["rag", "retrieval augmented generation", "retrieval-augmented generation"]),
    "LLMs": ("ml_ai", ["llm", "llms", "large language model", "large language models"]),
    "GenAI": ("ml_ai", ["genai", "generative ai"]),
    "NLP": ("ml_ai", ["nlp", "natural language processing"]),
    "OpenAI API": ("ml_ai", ["openai"]),
    "Gemini API": ("ml_ai", ["gemini"]),
    "Vector Databases": ("database", ["pgvector", "pinecone", "qdrant", "weaviate", "chroma", "faiss"]),
    "MLOps": ("ml_ai", ["mlops", "mlflow", "kubeflow", "weights & biases", "wandb"]),
    "Docker": ("cloud", ["docker"]),
    "Kubernetes": ("cloud", ["kubernetes", "k8s"]),
    "AWS": ("cloud", ["aws", "amazon web services", "s3", "ec2", "lambda", "sagemaker"]),
    "GCP": ("cloud", ["gcp", "google cloud", "vertex ai"]),
    "Azure": ("cloud", ["azure", "azure ml"]),
    "Git": ("tool", ["git", "github", "gitlab"]),
    "React": ("framework", ["react", "react.js"]),
    "TypeScript": ("language", ["typescript"]),
    "Playwright": ("tool", ["playwright"]),
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4,5}")
URL_RE = re.compile(r"https?://[^\s,)>]+", re.IGNORECASE)
EXPERIENCE_YEARS_RE = re.compile(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp)", re.IGNORECASE)

SECTION_HEADERS = ("summary", "profile", "skills", "experience", "work experience", "projects", "education", "certifications")


class ResumeValidationError(ValueError):
    """Raised when an uploaded resume file fails validation or PDF parsing."""


@dataclass
class ParsedResumeResult:
    """Structured candidate facts extracted from a PDF resume."""

    extracted_text: str
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    years_of_experience: float = 0.0
    headline: str = ""
    summary: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    skills: list[dict[str, str]] = field(default_factory=list)
    experience: list[dict[str, Any]] = field(default_factory=list)
    education: list[dict[str, Any]] = field(default_factory=list)
    projects: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "location": self.location,
            "years_of_experience": self.years_of_experience,
            "headline": self.headline,
            "summary": self.summary,
            "linkedin_url": self.linkedin_url,
            "github_url": self.github_url,
            "portfolio_url": self.portfolio_url,
            "skills": self.skills,
            "experience": self.experience,
            "education": self.education,
            "projects": self.projects,
        }


def sanitize_filename(filename: str) -> str:
    """Normalize uploaded filename to safe characters."""
    name = Path(filename or "resume.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return cleaned or "resume.pdf"


def validate_pdf_upload(filename: str, content: bytes, max_mb: int = 5) -> str:
    """Validate PDF extension, magic header, and maximum byte size."""
    safe_name = sanitize_filename(filename)
    if not safe_name.lower().endswith(".pdf"):
        raise ResumeValidationError("Only PDF files (.pdf) are supported.")
    if not content:
        raise ResumeValidationError("Uploaded file is empty.")
    max_bytes = max_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise ResumeValidationError(f"Resume PDF exceeds the {max_mb} MB size limit.")
    if not content.lstrip().startswith(PDF_MAGIC_HEADER):
        raise ResumeValidationError("File content is not a valid PDF document.")
    return safe_name


def compute_sha256(content: bytes) -> str:
    """Return hex SHA-256 digest of file bytes."""
    return hashlib.sha256(content).hexdigest()


def extract_pdf_text(content: bytes) -> str:
    """Extract normalized plain text from PDF bytes using pypdf."""
    try:
        reader = PdfReader(BytesIO(content))
        pages_text = [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception as exc:
        raise ResumeValidationError("Could not read text from the uploaded PDF.") from exc
    combined = "\n\n".join(part for part in pages_text if part)
    return combined.strip()


def extract_skills_from_text(text: str) -> list[dict[str, str]]:
    """Extract normalized skills from any resume or job description text."""
    lower_text = (text or "").lower()
    found: list[dict[str, str]] = []
    for canonical, (category, aliases) in SKILL_TAXONOMY.items():
        for alias in aliases:
            pattern = rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])"
            if re.search(pattern, lower_text):
                found.append(
                    {
                        "skill_name": canonical,
                        "normalized_name": canonical.lower(),
                        "category": category,
                    }
                )
                break
    return found


def _extract_skills(text: str) -> list[dict[str, str]]:
    return extract_skills_from_text(text)


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        normalized = stripped.lower().rstrip(":")
        if normalized in SECTION_HEADERS and len(stripped) <= 35:
            current = "experience" if normalized == "work experience" else normalized
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(stripped)
    return sections


def parse_resume_deterministic(extracted_text: str) -> ParsedResumeResult:
    """Extract candidate contact details, links, skills, and sections without LLM calls."""
    lines = [line.strip() for line in extracted_text.splitlines() if line.strip()]
    sections = _split_sections(lines)

    full_name = ""
    for line in sections.get("header", [])[:3]:
        if not EMAIL_RE.search(line) and not URL_RE.search(line) and len(line.split()) <= 5:
            full_name = line
            break

    email_match = EMAIL_RE.search(extracted_text)
    phone_match = PHONE_RE.search(extracted_text)

    linkedin_url = ""
    github_url = ""
    portfolio_url = ""
    for url in URL_RE.findall(extracted_text):
        lower_url = url.lower()
        if "linkedin.com" in lower_url and not linkedin_url:
            linkedin_url = url
        elif "github.com" in lower_url and not github_url:
            github_url = url
        elif not portfolio_url:
            portfolio_url = url

    years_matches = [float(val) for val in EXPERIENCE_YEARS_RE.findall(extracted_text)]
    years_of_experience = max(years_matches) if years_matches else 0.0

    summary_lines = sections.get("summary") or sections.get("profile") or []
    summary = " ".join(summary_lines[:5])

    experience = [{"summary": line} for line in sections.get("experience", [])[:8]]
    education = [{"summary": line} for line in sections.get("education", [])[:5]]
    projects = [{"summary": line} for line in sections.get("projects", [])[:6]]

    return ParsedResumeResult(
        extracted_text=extracted_text,
        full_name=full_name,
        email=email_match.group(0) if email_match else "",
        phone=phone_match.group(0).strip() if phone_match else "",
        years_of_experience=years_of_experience,
        summary=summary,
        linkedin_url=linkedin_url,
        github_url=github_url,
        portfolio_url=portfolio_url,
        skills=_extract_skills(extracted_text),
        experience=experience,
        education=education,
        projects=projects,
    )


def parse_resume_text(
    extracted_text: str,
    llm_provider: LLMProvider | None = None,
    use_llm_enrichment: bool = False,
) -> ParsedResumeResult:
    """Parse resume deterministically first, with optional strictly factual LLM enrichment."""
    result = parse_resume_deterministic(extracted_text)
    if not use_llm_enrichment or llm_provider is None or llm_provider.provider_name == "mock":
        return result

    prompt = (
        "Extract ONLY factual fields present in this resume text as JSON with keys: "
        "full_name, location, headline, years_of_experience (number), summary. "
        "Do NOT invent or infer anything not explicitly written.\n\n"
        f"{extracted_text[:6000]}"
    )
    try:
        llm_resp = llm_provider.generate_json(
            prompt=prompt,
            system_instruction="You extract verified facts from resume text without fabrication.",
        )
        data = llm_resp.parsed_json or {}
        if not result.full_name and data.get("full_name"):
            result.full_name = str(data["full_name"])[:160]
        if not result.location and data.get("location"):
            result.location = str(data["location"])[:160]
        if not result.headline and data.get("headline"):
            result.headline = str(data["headline"])[:240]
        if result.years_of_experience == 0.0 and isinstance(data.get("years_of_experience"), (int, float)):
            result.years_of_experience = max(0.0, float(data["years_of_experience"]))
        if not result.summary and data.get("summary"):
            result.summary = str(data["summary"])[:1500]
    except Exception:
        # Fall back cleanly to deterministic extraction if optional LLM call fails.
        pass

    return result
