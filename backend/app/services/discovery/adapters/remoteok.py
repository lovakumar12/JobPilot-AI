"""RemoteOK public remote jobs API adapter (100% free, no API key required)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord, title_matches_variations


class RemoteOKAdapter(JobSourceAdapter):
    """Queries RemoteOK's free public JSON feed without requiring an API key."""

    source_key = "remoteok"
    display_name = "RemoteOK (Free Keyless)"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.0

    _BASE_URL = "https://remoteok.com/api"

    def __init__(self, enabled: bool = True, client: httpx.Client | None = None) -> None:
        self.enabled = enabled
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return self.enabled and settings.enable_remoteok_source

    def estimate_request_count(self, query: JobSearchQuery, variation_count: int) -> int:
        return 1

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
            requests_made += 1
            resp = client.get(
                self._BASE_URL,
                headers={"User-Agent": "JobPilotAI/1.0 (+https://github.com)"},
            )
            resp.raise_for_status()
            payload = resp.json()
            items = payload if isinstance(payload, list) else (payload.get("jobs") or [])

            for item in items:
                if not isinstance(item, dict) or not item.get("position"):
                    continue
                title = str(item.get("position") or "")
                if variations and not title_matches_variations(title, variations):
                    continue

                sal_min = item.get("salary_min")
                sal_max = item.get("salary_max")
                salary_text = f"${sal_min}-${sal_max}" if sal_min and sal_max else ""
                loc = str(item.get("location") or "").strip() or "Remote"

                results.append(
                    self.build_record(
                        external_job_id=str(item.get("id") or item.get("slug") or ""),
                        source_name=self.source_key,
                        company_name=str(item.get("company") or ""),
                        title=title,
                        location=loc,
                        employment_type="Full-time",
                        description=str(item.get("description") or ""),
                        original_url=str(item.get("apply_url") or item.get("url") or ""),
                        raw_posted_at=item.get("date") or item.get("epoch"),
                        salary_text=salary_text,
                        publisher="RemoteOK",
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
