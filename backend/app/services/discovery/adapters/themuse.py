"""The Muse public jobs API adapter (free keyless tier, optional free API key)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class TheMuseAdapter(JobSourceAdapter):
    """Queries The Muse public jobs API without requiring a credit card."""

    source_key = "themuse"
    display_name = "The Muse (Free Public)"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.0

    _BASE_URL = "https://www.themuse.com/api/public/jobs"

    def __init__(self, api_key: str = "", enabled: bool = True, client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self.enabled = enabled
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return self.enabled and settings.enable_themuse_source

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        title_terms = [t.lower() for t in variations]
        results: list[NormalizedJobRecord] = []
        requests_made = 0

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for page in (1, 2):
                if len(results) >= max_results:
                    break
                params: dict[str, str] = {"page": str(page), "descending": "true"}
                if self.api_key:
                    params["api_key"] = self.api_key
                requests_made += 1
                resp = client.get(self._BASE_URL, params=params)
                resp.raise_for_status()
                items = resp.json().get("results") or []
                if not items:
                    break
                for item in items:
                    title = item.get("name") or ""
                    if title_terms and not any(
                        any(w in title.lower() for w in term.split()) for term in title_terms
                    ):
                        continue
                    locs = [l.get("name", "") for l in (item.get("locations") or []) if l.get("name")]
                    refs = item.get("refs") or {}
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("id") or ""),
                            source_name=self.source_key,
                            company_name=(item.get("company") or {}).get("name") or "",
                            title=title,
                            location=", ".join(locs) or "Remote",
                            employment_type="Full-time",
                            description=item.get("contents") or "",
                            original_url=refs.get("landing_page") or "",
                            raw_posted_at=item.get("publication_date"),
                            publisher="The Muse",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
