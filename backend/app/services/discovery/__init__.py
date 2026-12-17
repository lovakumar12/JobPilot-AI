"""Job Discovery service exports."""

from app.services.discovery.date_utils import (
    DATE_UNVERIFIED,
    DATE_VERIFIED,
    IST,
    is_within_freshness_window,
    now_ist,
    parse_publication_date_ist,
    to_ist,
)
from app.services.discovery.dedup import (
    JobSearchQuery,
    NormalizedJobRecord,
    canonicalize_url,
    compute_dedup_fingerprint,
    deduplicate_jobs,
    generate_title_variations,
    matches_hard_preferences,
    title_matches_variations,
)

__all__ = [
    "DATE_UNVERIFIED",
    "DATE_VERIFIED",
    "IST",
    "JobSearchQuery",
    "NormalizedJobRecord",
    "canonicalize_url",
    "compute_dedup_fingerprint",
    "deduplicate_jobs",
    "generate_title_variations",
    "is_within_freshness_window",
    "matches_hard_preferences",
    "now_ist",
    "parse_publication_date_ist",
    "title_matches_variations",
    "to_ist",
]
