"""Adzuna optional secondary job discovery adapter."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class AdzunaAdapter(JobSourceAdapter):
    """Queries Adzuna REST API for regional listings."""

    source_key = "adzuna"
    display_name = "Adzuna API"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.0

    def __init__(
        self,
        app_id: str = "",
        api_key: str = "",
        country: str = "in",
        client: httpx.Client | None = None,
    ) -> None:
        self.app_id = app_id
        self.api_key = api_key
        self.country = country or "in"
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return bool((self.app_id or settings.adzuna_app_id) and (self.api_key or settings.adzuna_api_key))

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        if not self.is_configured(Settings()):
            return [], 0

        results: list[NormalizedJobRecord] = []
        requests_made = 0
        where_hint = query.locations[0] if query.locations else "India"

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for title in variations[:2]:
                if len(results) >= max_results:
                    break
                url = f"https://api.adzuna.com/v1/api/jobs/{self.country}/search/1"
                params = {
                    "app_id": self.app_id,
                    "app_key": self.api_key,
                    "what": title,
                    "where": where_hint,
                    "results_per_page": min(25, max_results),
                }
                requests_made += 1
                resp = client.get(url, params=params)
                resp.raise_for_status()
                items = resp.json().get("results") or []
                for item in items:
                    salary = ""
                    if item.get("salary_min") or item.get("salary_max"):
                        salary = f"{item.get('salary_min', '')}-{item.get('salary_max', '')}"
                    results.append(
                        self.build_record(
                            external_job_id=str(item.get("id") or ""),
                            source_name=self.source_key,
                            company_name=(item.get("company") or {}).get("display_name") or "",
                            title=item.get("title") or "",
                            location=(item.get("location") or {}).get("display_name") or "",
                            employment_type=item.get("contract_time") or "",
                            description=item.get("description") or "",
                            original_url=item.get("redirect_url") or "",
                            raw_posted_at=item.get("created"),
                            salary_text=salary,
                            publisher="Adzuna",
                            is_mock=False,
                            raw_payload=item,
                        )
                    )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
