"""Public Lever Postings API adapter (direct ATS discovery)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class LeverAdapter(JobSourceAdapter):
    """Fetches public postings from configured Lever company career sites."""

    source_key = "lever"
    display_name = "Lever Postings"
    source_type = "ats_direct"
    supports_auto_apply = True
    estimated_cost_per_request_usd = 0.0

    def __init__(self, company_slugs: list[str] | None = None, client: httpx.Client | None = None) -> None:
        self.company_slugs = company_slugs or []
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return bool(self.company_slugs or settings.lever_company_slugs.strip())

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        slugs = query.lever_companies or self.company_slugs
        if not slugs:
            return [], 0

        title_terms = [t.lower() for t in variations]
        results: list[NormalizedJobRecord] = []
        requests_made = 0

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for slug in slugs[:10]:
                if len(results) >= max_results:
                    break
                url = f"https://api.lever.co/v0/postings/{slug.strip()}"
                requests_made += 1
                resp = client.get(url, params={"mode": "json"})
                resp.raise_for_status()
                jobs = resp.json() or []
                for item in jobs:
                    title = item.get("text") or ""
                    if title_terms and not any(term in title.lower() for term in title_terms):
                        continue
                    cats = item.get("categories") or {}
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("id") or ""),
                            source_name=self.source_key,
                            company_name=slug.replace("-", " ").title(),
                            title=title,
                            location=cats.get("location") or "",
                            employment_type=cats.get("commitment") or "Full-time",
                            description=item.get("descriptionPlain") or item.get("description") or "",
                            original_url=item.get("hostedUrl") or item.get("applyUrl") or "",
                            raw_posted_at=item.get("createdAt"),
                            publisher="Lever",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
