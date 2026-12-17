"""Public Greenhouse Job Board API adapter (direct ATS discovery)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class GreenhouseAdapter(JobSourceAdapter):
    """Fetches public postings from configured Greenhouse company boards."""

    source_key = "greenhouse"
    display_name = "Greenhouse Boards"
    source_type = "ats_direct"
    supports_auto_apply = True
    estimated_cost_per_request_usd = 0.0

    def __init__(self, board_tokens: list[str] | None = None, client: httpx.Client | None = None) -> None:
        self.board_tokens = board_tokens or []
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return bool(self.board_tokens or settings.greenhouse_board_tokens.strip())

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        tokens = query.greenhouse_boards or self.board_tokens
        if not tokens:
            return [], 0

        title_terms = [t.lower() for t in variations]
        results: list[NormalizedJobRecord] = []
        requests_made = 0

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for token in tokens[:10]:
                if len(results) >= max_results:
                    break
                url = f"https://boards-api.greenhouse.io/v1/boards/{token.strip()}/jobs"
                requests_made += 1
                resp = client.get(url, params={"content": "true"})
                resp.raise_for_status()
                jobs = resp.json().get("jobs") or []
                for item in jobs:
                    title = item.get("title") or ""
                    if title_terms and not any(term in title.lower() for term in title_terms):
                        continue
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("id") or ""),
                            source_name=self.source_key,
                            company_name=token.replace("-", " ").title(),
                            title=title,
                            location=(item.get("location") or {}).get("name") or "",
                            employment_type="Full-time",
                            description=item.get("content") or "",
                            original_url=item.get("absolute_url") or "",
                            raw_posted_at=item.get("first_published") or item.get("updated_at"),
                            raw_updated_at=item.get("updated_at"),
                            publisher="Greenhouse",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
