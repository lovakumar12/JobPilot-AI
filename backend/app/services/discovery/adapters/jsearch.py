"""JSearch (RapidAPI) job discovery adapter with pagination."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class JSearchAdapter(JobSourceAdapter):
    """Queries RapidAPI JSearch across title variations and pages."""

    source_key = "jsearch"
    display_name = "JSearch API"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.005

    _BASE_URL = "https://jsearch.p.rapidapi.com/search"

    def __init__(self, api_key: str = "", client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return bool(self.api_key or settings.jsearch_api_key)

    @staticmethod
    def _map_date_posted(date_filter: str) -> str:
        if date_filter == "today":
            return "today"
        if date_filter in {"yesterday", "last_3_days"}:
            return "3days"
        return "week"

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
        headers = {
            "X-RapidAPI-Key": self.api_key,
            "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
        }

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for title in variations[:3]:
                if len(results) >= max_results:
                    break
                for page in (1, 2):
                    if len(results) >= max_results:
                        break
                    params = {
                        "query": f"{title} in {location_hint}",
                        "page": str(page),
                        "num_pages": "1",
                        "date_posted": self._map_date_posted(query.date_filter),
                    }
                    requests_made += 1
                    resp = client.get(self._BASE_URL, headers=headers, params=params)
                    resp.raise_for_status()
                    items = resp.json().get("data") or []
                    if not items:
                        break
                    for item in items:
                        city = item.get("job_city") or ""
                        country = item.get("job_country") or ""
                        loc = ", ".join(p for p in (city, country) if p) or (
                            "Remote" if item.get("job_is_remote") else ""
                        )
                        salary = ""
                        if item.get("job_min_salary") or item.get("job_max_salary"):
                            salary = f"{item.get('job_salary_currency', '')} {item.get('job_min_salary', '')}-{item.get('job_max_salary', '')}".strip()
                        req_exp = item.get("job_required_experience") or {}
                        months = req_exp.get("required_experience_in_months")
                        exp_text = f"{round(months / 12, 1)} years" if isinstance(months, (int, float)) else ""

                        results.append(
                            self.build_record(
                                external_job_id=item.get("job_id") or "",
                                source_name=self.source_key,
                                company_name=item.get("employer_name") or "",
                                title=item.get("job_title") or "",
                                location=loc,
                                employment_type=item.get("job_employment_type") or "",
                                description=item.get("job_description") or "",
                                original_url=item.get("job_apply_link") or item.get("job_google_link") or "",
                                raw_posted_at=item.get("job_posted_at_datetime_utc") or item.get("job_posted_at_timestamp"),
                                salary_text=salary,
                                experience_req=exp_text,
                                publisher=item.get("job_publisher") or "",
                                is_mock=False,
                                raw_payload=item,
                            )
                        )
        finally:
            if close_after:
                client.close()

        return results[:max_results], requests_made
