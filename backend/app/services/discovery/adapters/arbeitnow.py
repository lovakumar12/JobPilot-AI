"""Arbeitnow public ATS-aggregated job board adapter (100% free, no API key required)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord, title_matches_variations


class ArbeitnowAdapter(JobSourceAdapter):
    """Queries Arbeitnow's keyless public JSON feed (Greenhouse/Lever/Ashby/remote roles)."""

    source_key = "arbeitnow"
    display_name = "Arbeitnow (Free Keyless)"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.0

    _BASE_URL = "https://www.arbeitnow.com/api/job-board-api"

    def __init__(self, enabled: bool = True, client: httpx.Client | None = None) -> None:
        self.enabled = enabled
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return self.enabled and settings.enable_arbeitnow_source

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        title_terms = variations
        results: list[NormalizedJobRecord] = []
        requests_made = 0

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for page in (1, 2, 3):
                if len(results) >= max_results:
                    break
                requests_made += 1
                resp = client.get(self._BASE_URL, params={"page": str(page)})
                resp.raise_for_status()
                items = resp.json().get("data") or []
                if not items:
                    break
                for item in items:
                    title = item.get("title") or ""
                    if title_terms and not title_matches_variations(title, title_terms):
                        continue
                    loc = "Remote" if item.get("remote") else (item.get("location") or "")
                    job_types = item.get("job_types") or []
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("slug") or ""),
                            source_name=self.source_key,
                            company_name=item.get("company_name") or "",
                            title=title,
                            location=loc,
                            employment_type=", ".join(job_types) if job_types else "Full-time",
                            description=item.get("description") or "",
                            original_url=item.get("url") or "",
                            raw_posted_at=item.get("created_at"),
                            publisher="Arbeitnow",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
