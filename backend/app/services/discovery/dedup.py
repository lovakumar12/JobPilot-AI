"""Title variations, origin attribution, URL canonicalization, and deduplication."""

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from app.services.discovery.date_utils import DATE_UNVERIFIED, DATE_VERIFIED

_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "trk", "source", "gh_src"}

_TITLE_VARIATION_MAP: dict[str, list[str]] = {
    "ai engineer": ["AI Engineer", "GenAI Engineer", "LLM Engineer", "Python AI Engineer"],
    "ml engineer": ["ML Engineer", "Machine Learning Engineer", "AI Engineer"],
    "data scientist": ["Data Scientist", "Applied Scientist", "ML Data Scientist"],
    "ai analyst": ["AI Analyst", "Machine Learning Analyst", "Data & AI Analyst"],
    "genai engineer": ["GenAI Engineer", "Generative AI Engineer", "LLM Engineer"],
    "llm engineer": ["LLM Engineer", "GenAI Engineer", "AI Engineer"],
    "python ai engineer": ["Python AI Engineer", "AI Engineer", "FastAPI AI Engineer"],
}

_PLATFORM_DOMAINS: tuple[tuple[str, str, str], ...] = (
    ("linkedin.com", "LinkedIn", "manual_only"),
    ("naukri.com", "Naukri", "manual_only"),
    ("indeed.", "Indeed", "manual_only"),
    ("glassdoor.", "Glassdoor", "manual_only"),
    ("foundit.", "Foundit", "manual_only"),
    ("monsterindia.", "Foundit", "manual_only"),
    ("shine.com", "Shine", "manual_only"),
    ("apna.co", "Apna", "manual_only"),
    ("instahyre.com", "Instahyre", "manual_only"),
    ("greenhouse.io", "Greenhouse", "ats_api"),
    ("lever.co", "Lever", "ats_api"),
    ("ashbyhq.com", "Ashby", "public_form"),
    ("workable.com", "Workable", "public_form"),
    ("smartrecruiters.com", "SmartRecruiters", "public_form"),
    ("myworkdayjobs.com", "Workday", "manual_only"),
)

_EXP_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)", re.IGNORECASE)
_EXP_MIN_RE = re.compile(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)", re.IGNORECASE)


@dataclass
class JobSearchQuery:
    """Normalized query parameters passed to discovery adapters."""

    titles: list[str]
    min_experience: float = 0.0
    max_experience: float = 10.0
    locations: list[str] = field(default_factory=list)
    date_filter: str = "last_3_days"
    custom_days: int | None = None
    employment_types: list[str] = field(default_factory=list)
    min_salary: int | None = None
    target_count: int = 50
    greenhouse_boards: list[str] = field(default_factory=list)
    lever_companies: list[str] = field(default_factory=list)
    include_mock: bool = True
    include_unverified_dates: bool = True


@dataclass
class NormalizedJobRecord:
    """Source-agnostic normalized job listing produced by every adapter."""

    external_job_id: str
    source_name: str
    origin_platform: str
    company_name: str
    title: str
    location: str
    employment_type: str
    experience_req: str
    min_exp_years: float | None
    max_exp_years: float | None
    description: str
    salary_text: str
    posted_at_ist: datetime | None
    updated_at_ist: datetime | None
    discovered_at: datetime
    original_url: str
    canonical_url: str
    dedup_fingerprint: str
    application_method: str
    date_verification_status: str
    is_expired: bool = False
    is_mock: bool = False
    raw_payload_json: dict[str, Any] = field(default_factory=dict)


def generate_title_variations(titles: list[str], max_variations: int = 6) -> list[str]:
    """Expand seed job titles into deterministic unique search variations."""
    result: list[str] = []
    seen: set[str] = set()

    def _add(val: str) -> None:
        clean = " ".join(val.split()).strip()
        key = clean.lower()
        if clean and key not in seen and len(result) < max_variations:
            seen.add(key)
            result.append(clean)

    for title in titles:
        _add(title)
    for title in titles:
        for variant in _TITLE_VARIATION_MAP.get(title.strip().lower(), []):
            _add(variant)
    return result


def canonicalize_url(url: str) -> str:
    """Normalize a job URL by stripping tracking query parameters and trailing slashes."""
    raw = (url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    filtered_qs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    clean_path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower() or "https",
            parsed.netloc.lower(),
            clean_path,
            "",
            urlencode(filtered_qs),
            "",
        )
    )


def infer_origin_and_method(url: str, publisher: str = "", source_name: str = "") -> tuple[str, str]:
    """Identify the origin platform and whether automated application is supported."""
    lower_url = (url or "").lower()
    lower_pub = (publisher or "").lower()

    for domain_fragment, platform_name, method in _PLATFORM_DOMAINS:
        if domain_fragment in lower_url or platform_name.lower() in lower_pub:
            return platform_name, method

    if source_name == "greenhouse":
        return "Greenhouse", "ats_api"
    if source_name == "lever":
        return "Lever", "ats_api"
    if publisher.strip():
        return publisher.strip()[:80], "public_form"
    return "Company Career Page", "public_form"


def parse_experience_bounds(text: str) -> tuple[float | None, float | None]:
    """Extract (min_years, max_years) from requirement text when present."""
    if not text:
        return None, None
    if range_match := _EXP_RANGE_RE.search(text):
        low, high = float(range_match.group(1)), float(range_match.group(2))
        if 0 <= low <= 15 and low <= high <= 20:
            return low, high
    if min_match := _EXP_MIN_RE.search(text):
        val = float(min_match.group(1))
        if 0 <= val <= 15:
            return val, None
    return None, None


def compute_dedup_fingerprint(company_name: str, title: str, location: str) -> str:
    """Create a normalized hash fingerprint for cross-source job deduplication."""
    def _norm(val: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (val or "").lower()).strip()

    company_norm = re.sub(r"\b(inc|llc|ltd|pvt|private|limited|corp|technologies|tech)\b", "", _norm(company_name))
    key = f"{' '.join(company_norm.split())}|{_norm(title)}|{_norm(location).split(' ')[0] if location else ''}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _record_priority(record: NormalizedJobRecord) -> tuple[int, int, int]:
    """Rank higher-fidelity sources and verified dates above weaker duplicates."""
    source_rank = 3 if record.source_name in {"greenhouse", "lever"} else (1 if record.is_mock else 2)
    date_rank = 1 if record.date_verification_status == DATE_VERIFIED else 0
    method_rank = 2 if record.application_method == "ats_api" else (1 if record.application_method == "public_form" else 0)
    return (source_rank, date_rank, method_rank)


def deduplicate_jobs(records: list[NormalizedJobRecord]) -> list[NormalizedJobRecord]:
    """Deduplicate jobs by canonical URL, source external ID, and company/title fingerprint."""
    by_canonical: dict[str, NormalizedJobRecord] = {}
    by_ext: dict[tuple[str, str], NormalizedJobRecord] = {}
    by_fp: dict[str, NormalizedJobRecord] = {}

    for rec in records:
        ext_key = (rec.source_name, rec.external_job_id)
        existing = (
            by_canonical.get(rec.canonical_url)
            or by_ext.get(ext_key)
            or by_fp.get(rec.dedup_fingerprint)
        )
        if existing is None or _record_priority(rec) > _record_priority(existing):
            if existing is not None:
                # Remove old keys before replacing with higher-priority record
                by_canonical.pop(existing.canonical_url, None)
                by_ext.pop((existing.source_name, existing.external_job_id), None)
                by_fp.pop(existing.dedup_fingerprint, None)
            if rec.canonical_url:
                by_canonical[rec.canonical_url] = rec
            by_ext[ext_key] = rec
            by_fp[rec.dedup_fingerprint] = rec

    # Preserve deterministic order from unique values
    seen_ids: set[int] = set()
    unique: list[NormalizedJobRecord] = []
    for rec in by_fp.values():
        obj_id = id(rec)
        if obj_id not in seen_ids:
            seen_ids.add(obj_id)
            unique.append(rec)
    return unique


def title_matches_variations(job_title: str, variations: list[str]) -> bool:
    """Return True when a job title matches a target phrase or AI/ML domain keyword."""
    title_lower = " ".join((job_title or "").lower().split())
    if not title_lower:
        return False
    if not variations:
        return True

    for term in variations:
        t = " ".join(term.lower().split())
        if t and t in title_lower:
            return True

    domain_phrase_hints = (
        "machine learning",
        "artificial intelligence",
        "generative ai",
        "genai",
        "large language",
        "deep learning",
        "computer vision",
        "natural language",
        "data scientist",
        "applied scientist",
        "mlops",
        "ai engineer",
        "ml engineer",
    )
    if any(p in title_lower for p in domain_phrase_hints):
        return True

    if re.search(r"\b(ai|ml|genai|llm|nlp|rag)\b", title_lower) and re.search(
        r"\b(engineer|developer|scientist|architect|analyst|researcher|intern|lead|specialist)\b",
        title_lower,
    ):
        return True

    return False


def matches_hard_preferences(record: NormalizedJobRecord, query: JobSearchQuery) -> bool:
    """Filter out expired jobs and enforce experience, location, and employment preferences."""
    if record.is_expired:
        return False

    if query.locations:
        loc_field = (record.location or "").strip().lower()
        loc_text = loc_field if loc_field else f"{record.title} {record.description[:250]}".lower()
        allowed_locs: set[str] = set()
        for loc in query.locations:
            low = loc.strip().lower()
            if not low:
                continue
            allowed_locs.add(low)
            if low == "bengaluru":
                allowed_locs.add("bangalore")
            elif low == "bangalore":
                allowed_locs.add("bengaluru")
            elif low == "mumbai":
                allowed_locs.add("bombay")
            elif low == "remote":
                allowed_locs.update(
                    {"remote", "worldwide", "anywhere", "global", "work from home", "wfh", "distributed", "apac"}
                )
            elif low == "india":
                allowed_locs.update(
                    {
                        "india",
                        "bengaluru",
                        "bangalore",
                        "hyderabad",
                        "chennai",
                        "pune",
                        "mumbai",
                        "delhi",
                        "ncr",
                        "gurgaon",
                        "gurugram",
                        "noida",
                        "kolkata",
                    }
                )

        # Reject region-exclusive remote listings like "USA Only" unless India/USA matches
        loc_only = (record.location or "").lower()
        if ("us only" in loc_only or "usa only" in loc_only or "europe only" in loc_only or "uk only" in loc_only) and "india" not in loc_only:
            return False

        if not any(loc in loc_text for loc in allowed_locs):
            return False

    if query.employment_types and record.employment_type:
        emp_norm = re.sub(r"[\s\-_]+", "", record.employment_type.lower())
        emp_matched = False
        for et in query.employment_types:
            et_norm = re.sub(r"[\s\-_]+", "", et.lower())
            if et_norm in emp_norm or emp_norm in et_norm:
                emp_matched = True
                break
            if et_norm == "contract" and "freelance" in emp_norm:
                emp_matched = True
                break
            if et_norm == "internship" and "intern" in emp_norm:
                emp_matched = True
                break
        if not emp_matched:
            return False

    if record.min_exp_years is not None and record.min_exp_years > query.max_experience + 1.0:
        return False
    if record.max_exp_years is not None and record.max_exp_years < max(0.0, query.min_experience - 1.0):
        return False

    return True
