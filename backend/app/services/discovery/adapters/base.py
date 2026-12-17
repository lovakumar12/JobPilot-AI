"""Abstract interface and shared record builder for job discovery adapters."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from app.core.config import Settings
from app.services.discovery.date_utils import DATE_UNVERIFIED, now_ist, parse_publication_date_ist
from app.services.discovery.dedup import (
    JobSearchQuery,
    NormalizedJobRecord,
    canonicalize_url,
    compute_dedup_fingerprint,
    infer_origin_and_method,
    parse_experience_bounds,
)


class JobSourceAdapter(ABC):
    """Source adapter contract so new job providers plug in without changing core search."""

    source_key: str
    display_name: str
    source_type: str  # aggregator | ats_direct | mock
    supports_auto_apply: bool = False
    estimated_cost_per_request_usd: float = 0.0

    @abstractmethod
    def is_configured(self, settings: Settings) -> bool:
        """Return True when required credentials or public targets are configured."""

    def estimate_request_count(self, query: JobSearchQuery, variation_count: int) -> int:
        """Estimate HTTP calls required for the given search."""
        return max(1, min(variation_count, 3))

    def estimate_cost_usd(self, query: JobSearchQuery, variation_count: int) -> float:
        """Return estimated USD spend for this adapter before running the search."""
        return round(
            self.estimate_request_count(query, variation_count) * self.estimated_cost_per_request_usd,
            4,
        )

    @abstractmethod
    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        """Query the source and return (normalized_jobs, api_requests_made)."""

    @staticmethod
    def build_record(
        *,
        external_job_id: str,
        source_name: str,
        company_name: str,
        title: str,
        location: str,
        employment_type: str,
        description: str,
        original_url: str,
        raw_posted_at: str | int | float | datetime | None = None,
        raw_updated_at: str | int | float | datetime | None = None,
        salary_text: str = "",
        experience_req: str = "",
        publisher: str = "",
        is_expired: bool = False,
        is_mock: bool = False,
        raw_payload: dict[str, Any] | None = None,
    ) -> NormalizedJobRecord:
        """Normalize raw adapter output into a canonical JobPilot record."""
        ref_now = now_ist()
        posted_dt, date_status = parse_publication_date_ist(raw_posted_at, reference_now_ist=ref_now)
        updated_dt, _ = parse_publication_date_ist(raw_updated_at, reference_now_ist=ref_now)
        origin_platform, app_method = infer_origin_and_method(
            url=original_url,
            publisher=publisher,
            source_name=source_name,
        )
        min_exp, max_exp = parse_experience_bounds(f"{experience_req}\n{description[:800]}")
        canon_url = canonicalize_url(original_url)
        fp = compute_dedup_fingerprint(company_name=company_name, title=title, location=location)

        return NormalizedJobRecord(
            external_job_id=str(external_job_id),
            source_name=source_name,
            origin_platform=origin_platform,
            company_name=company_name.strip() or "Unknown Company",
            title=title.strip() or "Untitled Role",
            location=location.strip(),
            employment_type=employment_type.strip(),
            experience_req=experience_req.strip(),
            min_exp_years=min_exp,
            max_exp_years=max_exp,
            description=description.strip(),
            salary_text=salary_text.strip(),
            posted_at_ist=posted_dt,
            updated_at_ist=updated_dt,
            discovered_at=ref_now,
            original_url=original_url.strip(),
            canonical_url=canon_url,
            dedup_fingerprint=fp,
            application_method=app_method,
            date_verification_status=date_status if posted_dt else DATE_UNVERIFIED,
            is_expired=is_expired,
            is_mock=is_mock,
            raw_payload_json=raw_payload or {},
        )
