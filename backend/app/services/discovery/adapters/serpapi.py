"""SerpApi Google Jobs adapter with pagination."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class SerpApiAdapter(JobSourceAdapter):
    """Queries SerpApi Google Jobs engine."""

    source_key = "serpapi"
    display_name = "SerpApi Google Jobs"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.01

    _BASE_URL = "https://serpapi.com/search.json"

    def __init__(self, api_key: str = "", client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return bool(self.api_key or settings.serpapi_api_key)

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
        location_hint = query.locations[0] if query.locations else "India"

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for title in variations[:2]:
                next_token: str | None = None
                for _page in range(2):
                    if len(results) >= max_results:
                        break
                    params = {
                        "engine": "google_jobs",
                        "q": f"{title} {location_hint}",
                        "gl": "in",
                        "hl": "en",
                        "api_key": self.api_key,
                    }
                    if next_token:
                        params["next_page_token"] = next_token
                    requests_made += 1
                    resp = client.get(self._BASE_URL, params=params)
                    resp.raise_for_status()
                    payload = resp.json()
                    jobs = payload.get("jobs_results") or []
                    if not jobs:
                        break

                    for item in jobs:
                        ext = item.get("detected_extensions") or {}
                        apply_opts = item.get("apply_options") or []
                        first_apply = apply_opts[0] if apply_opts else {}
                        apply_url = first_apply.get("link") or item.get("share_link") or ""
                        publisher = first_apply.get("title") or item.get("via") or ""

                        results.append(
                            self.build_record(
                                external_job_id=item.get("job_id") or apply_url,
                                source_name=self.source_key,
                                company_name=item.get("company_name") or "",
                                title=item.get("title") or "",
                                location=item.get("location") or "",
                                employment_type=ext.get("schedule_type") or "",
                                description=item.get("description") or "",
                                original_url=apply_url,
                                raw_posted_at=ext.get("posted_at"),
                                salary_text=ext.get("salary") or "",
                                publisher=publisher,
                                is_mock=False,
                                raw_payload=item,
                            )
                        )

                    next_token = (payload.get("serpapi_pagination") or {}).get("next_page_token")
                    if not next_token:
                        break
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
