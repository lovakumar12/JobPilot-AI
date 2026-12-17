"""Himalayas public remote jobs API adapter (100% free, no API key required)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord, title_matches_variations


class HimalayasAdapter(JobSourceAdapter):
    """Queries Himalayas' free public JSON feed without requiring an API key."""

    source_key = "himalayas"
    display_name = "Himalayas (Free Keyless)"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.0

    _BASE_URL = "https://himalayas.app/jobs/api"

    def __init__(self, enabled: bool = True, client: httpx.Client | None = None) -> None:
        self.enabled = enabled
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return self.enabled and settings.enable_himalayas_source

    def estimate_request_count(self, query: JobSearchQuery, variation_count: int) -> int:
        return 2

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
            for offset in (0, 50):
                if len(results) >= max_results:
                    break
                requests_made += 1
                resp = client.get(
                    self._BASE_URL,
                    params={"limit": "50", "offset": str(offset)},
                    headers={"User-Agent": "JobPilotAI/1.0 (+https://github.com)"},
                )
                resp.raise_for_status()
                items = resp.json().get("jobs") or []
                if not items:
                    break
                for item in items:
                    title = str(item.get("title") or "")
                    if variations and not title_matches_variations(title, variations):
                        continue
                    locs = [str(x) for x in (item.get("locationRestrictions") or []) if x]
                    loc = ", ".join(locs) if locs else "Remote"
                    min_sal = item.get("minSalary")
                    max_sal = item.get("maxSalary")
                    curr = item.get("currency") or ""
                    salary_text = f"{curr} {min_sal}-{max_sal}".strip() if min_sal and max_sal else ""
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("guid") or item.get("applicationLink") or ""),
                            source_name=self.source_key,
                            company_name=str(item.get("companyName") or ""),
                            title=title,
                            location=loc,
                            employment_type=str(item.get("employmentType") or "Full-time"),
                            description=str(item.get("description") or item.get("excerpt") or ""),
                            original_url=str(item.get("applicationLink") or item.get("guid") or ""),
                            raw_posted_at=item.get("pubDate"),
                            salary_text=salary_text,
                            publisher="Himalayas",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
                    if len(results) >= max_results:
                        break
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
