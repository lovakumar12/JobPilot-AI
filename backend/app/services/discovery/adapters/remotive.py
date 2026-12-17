"""Remotive public remote jobs adapter (100% free, no API key or credit card required)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord, title_matches_variations


class RemotiveAdapter(JobSourceAdapter):
    """Fetches public remote jobs from Remotive without requiring an API key."""

    source_key = "remotive"
    display_name = "Remotive (Free Keyless)"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.0

    _BASE_URL = "https://remotive.com/api/remote-jobs"

    def __init__(self, enabled: bool = True, client: httpx.Client | None = None) -> None:
        self.enabled = enabled
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return self.enabled and settings.enable_remotive_source

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        results: list[NormalizedJobRecord] = []
        requests_made = 0

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for term in variations[:4]:
                if len(results) >= max_results:
                    break
                requests_made += 1
                resp = client.get(self._BASE_URL, params={"search": term, "limit": min(25, max_results)})
                resp.raise_for_status()
                jobs = resp.json().get("jobs") or []
                for item in jobs:
                    title = item.get("title") or ""
                    if not title_matches_variations(title, variations):
                        continue
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("id") or ""),
                            source_name=self.source_key,
                            company_name=item.get("company_name") or "",
                            title=title,
                            location=item.get("candidate_required_location") or "Remote",
                            employment_type=item.get("job_type") or "Full-time",
                            description=item.get("description") or "",
                            original_url=item.get("url") or "",
                            raw_posted_at=item.get("publication_date"),
                            salary_text=item.get("salary") or "",
                            publisher="Remotive",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
