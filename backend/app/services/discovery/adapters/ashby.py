"""Public Ashby Job Board API adapter (100% free, no API key required)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class AshbyAdapter(JobSourceAdapter):
    """Fetches public postings from configured Ashby company career boards."""

    source_key = "ashby"
    display_name = "Ashby Boards (Free Keyless)"
    source_type = "ats_direct"
    supports_auto_apply = True
    estimated_cost_per_request_usd = 0.0

    def __init__(self, board_slugs: list[str] | None = None, client: httpx.Client | None = None) -> None:
        self.board_slugs = board_slugs or []
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return bool(self.board_slugs or settings.ashby_board_slugs.strip())

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        slugs = self.board_slugs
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
                url = f"https://api.ashbyhq.com/posting-api/job-board/{slug.strip()}"
                requests_made += 1
                resp = client.get(url, params={"includeCompensation": "true"})
                resp.raise_for_status()
                jobs = resp.json().get("jobs") or []
                for item in jobs:
                    title = item.get("title") or ""
                    if title_terms and not any(term in title.lower() for term in title_terms):
                        continue
                    loc = item.get("location") or ("Remote" if item.get("isRemote") else "")
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("id") or ""),
                            source_name=self.source_key,
                            company_name=slug.replace("-", " ").title(),
                            title=title,
                            location=loc,
                            employment_type=item.get("employmentType") or "Full-time",
                            description=item.get("descriptionPlain") or item.get("descriptionHtml") or "",
                            original_url=item.get("applyUrl") or item.get("jobUrl") or "",
                            raw_posted_at=item.get("publishedAt"),
                            salary_text=item.get("compensationTierSummary") or "",
                            publisher="Ashby",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
