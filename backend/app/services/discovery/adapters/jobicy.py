"""Jobicy public remote jobs API adapter (100% free, no API key required)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord, title_matches_variations


class JobicyAdapter(JobSourceAdapter):
    """Queries Jobicy's free public remote-jobs JSON API without requiring an API key."""

    source_key = "jobicy"
    display_name = "Jobicy (Free Keyless)"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.0

    _BASE_URL = "https://jobicy.com/api/v2/remote-jobs"

    def __init__(self, enabled: bool = True, client: httpx.Client | None = None) -> None:
        self.enabled = enabled
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return self.enabled and settings.enable_jobicy_source

    def estimate_request_count(self, query: JobSearchQuery, variation_count: int) -> int:
        return 2

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        results: list[NormalizedJobRecord] = []
        seen_ids: set[str] = set()
        requests_made = 0

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for tag in ("ai", "python"):
                if len(results) >= max_results:
                    break
                requests_made += 1
                resp = client.get(
                    self._BASE_URL,
                    params={"count": "50", "tag": tag},
                    headers={"User-Agent": "JobPilotAI/1.0 (+https://github.com)"},
                )
                resp.raise_for_status()
                items = resp.json().get("jobs") or []
                for item in items:
                    ext_id = str(item.get("id") or item.get("url") or "")
                    if not ext_id or ext_id in seen_ids:
                        continue
                    title = str(item.get("jobTitle") or "")
                    if variations and not title_matches_variations(title, variations):
                        continue
                    seen_ids.add(ext_id)
                    job_type = item.get("jobType")
                    if isinstance(job_type, list):
                        emp_type = ", ".join(str(x) for x in job_type)
                    else:
                        emp_type = str(job_type or "Full-time")
                    results.append(
                        self.build_record(
                            external_job_id=ext_id,
                            source_name=self.source_key,
                            company_name=str(item.get("companyName") or ""),
                            title=title,
                            location=str(item.get("jobGeo") or "Remote"),
                            employment_type=emp_type,
                            description=str(item.get("jobDescription") or item.get("jobExcerpt") or ""),
                            original_url=str(item.get("url") or ""),
                            raw_posted_at=item.get("pubDate"),
                            publisher="Jobicy",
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
