"""Serper.dev Google Search job discovery adapter (2,500 free queries, no credit card)."""

import httpx

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord, title_matches_variations

_BAD_TITLE_HINTS = ("job vacancies", "jobs in ", "vacancies in ", "salary in ")


class SerperAdapter(JobSourceAdapter):
    """Discovers fresh ATS and job-board links via Serper.dev Google Search."""

    source_key = "serper"
    display_name = "Serper.dev Google Search (2,500 Free)"
    source_type = "aggregator"
    estimated_cost_per_request_usd = 0.001

    _BASE_URL = "https://google.serper.dev/search"

    def __init__(self, api_key: str = "", client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self._client = client

    def is_configured(self, settings: Settings) -> bool:
        return bool(self.api_key or settings.serper_api_key)

    @staticmethod
    def _map_tbs(date_filter: str, custom_days: int | None = None) -> str:
        if date_filter == "today":
            return "qdr:d"
        if date_filter in {"yesterday", "last_3_days"}:
            return "qdr:d2"
        if date_filter == "custom" and (custom_days or 7) <= 7:
            return "qdr:w"
        return "qdr:m"

    @staticmethod
    def _is_valid_job_link(link: str, raw_title: str) -> bool:
        low_link = (link or "").lower()
        low_title = (raw_title or "").lower()
        if not low_link.startswith(("http://", "https://")):
            return False
        if "google.com/goto" in low_link or "google.com/search" in low_link:
            return False
        if any(hint in low_title for hint in _BAD_TITLE_HINTS):
            return False
        if "naukri.com/" in low_link and "/job-listings-" not in low_link:
            return False
        if "linkedin.com/" in low_link and "/jobs/view/" not in low_link:
            return False
        if "indeed.com/" in low_link and "/viewjob" not in low_link and "/rc/clk" not in low_link:
            return False
        return True

    @staticmethod
    def _extract_location(raw_title: str, snippet: str, allowed_locations: list[str]) -> str:
        """Pick an explicit matched location from title/snippet, or 'India / Remote' fallback."""
        text = f"{raw_title} {snippet}".lower()
        matched = [loc for loc in allowed_locations if loc.lower() in text]
        if matched:
            return ", ".join(matched[:2])
        if "bangalore" in text:
            return "Bengaluru"
        if "india" in text:
            return "India"
        if "remote" in text:
            return "Remote"
        # Google already filtered the page against the location clause
        return allowed_locations[0] if allowed_locations else "India"

    def estimate_request_count(self, query: JobSearchQuery, variation_count: int) -> int:
        return 10

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        if not self.api_key:
            return [], 0

        results: list[NormalizedJobRecord] = []
        seen_links: set[str] = set()
        requests_made = 0

        allowed_locs = query.locations or ["India", "Remote"]
        loc_simple = " OR ".join(allowed_locs[:3])
        if "india" not in loc_simple.lower():
            loc_simple = f"{loc_simple} OR India"

        v1 = variations[0] if len(variations) > 0 else "AI Engineer"
        v2 = variations[1] if len(variations) > 1 else "ML Engineer"
        v3 = variations[2] if len(variations) > 2 else "GenAI Engineer"
        v4 = variations[3] if len(variations) > 3 else "LLM Engineer"

        pair_a = f'"{v1}" OR "{v2}"'
        pair_b = f'"{v3}" OR "{v4}"'

        # Simple Google Search syntax (no complex nested parens) -> 10 results/call & compliant with free accounts
        search_queries = [
            f"site:job-boards.greenhouse.io {pair_a} India OR Remote",
            f"site:jobs.lever.co {pair_a} India OR Remote",
            f"site:jobs.ashbyhq.com {pair_a} India OR Remote",
            f"site:job-boards.greenhouse.io {pair_b} India OR Remote",
            f"site:jobs.lever.co {pair_b} India OR Remote",
            f"site:jobs.ashbyhq.com {pair_b} India OR Remote",
            f"site:linkedin.com/jobs/view {pair_a} {loc_simple}",
            f"site:linkedin.com/jobs/view {pair_b} {loc_simple}",
            f"site:naukri.com/job-listings {pair_a} {loc_simple}",
            f"site:in.indeed.com {pair_a} {loc_simple}",
        ]

        headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
        }

        client = self._client or httpx.Client(timeout=15.0)
        close_after = self._client is None
        try:
            for q_str in search_queries:
                if len(results) >= max_results:
                    break
                requests_made += 1
                resp = client.post(
                    self._BASE_URL,
                    headers=headers,
                    json={
                        "q": q_str,
                        "gl": "in",
                        "hl": "en",
                        "num": 10,
                        "tbs": self._map_tbs(query.date_filter, query.custom_days),
                    },
                )
                if resp.status_code >= 400:
                    continue
                organic = resp.json().get("organic") or []
                for item in organic:
                    link = (item.get("link") or "").strip()
                    raw_title = (item.get("title") or "").strip()
                    if not link or link in seen_links or not self._is_valid_job_link(link, raw_title):
                        continue
                    seen_links.add(link)

                    company = "Company Career Page"
                    if " - " in raw_title:
                        parts = raw_title.split(" - ")
                        if len(parts) >= 2:
                            company = parts[-1].strip()
                    elif " at " in raw_title:
                        company = raw_title.rsplit(" at ", 1)[-1].split("|")[0].strip()
                    elif " @ " in raw_title:
                        company = raw_title.rsplit(" @ ", 1)[-1].split("|")[0].strip()

                    title = raw_title.split(" - ")[0].split(" @ ")[0].strip()
                    if not title_matches_variations(title, variations):
                        continue

                    snippet = item.get("snippet") or ""
                    location = self._extract_location(raw_title, snippet, allowed_locs)

                    results.append(
                        self.build_record(
                            external_job_id=link,
                            source_name=self.source_key,
                            company_name=company,
                            title=title,
                            location=location[:120],
                            employment_type="Full-time",
                            description=snippet,
                            original_url=link,
                            raw_posted_at=item.get("date"),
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
