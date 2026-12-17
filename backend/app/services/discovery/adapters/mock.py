"""Realistic Mock Job Discovery Adapter clearly tagged is_mock=True for dev/testing."""

from datetime import timedelta

from app.core.config import Settings
from app.services.discovery.adapters.base import JobSourceAdapter
from app.services.discovery.date_utils import now_ist
from app.services.discovery.dedup import JobSearchQuery, NormalizedJobRecord


class MockJobAdapter(JobSourceAdapter):
    """Generates realistic Indian/Remote AI listings clearly marked is_mock=True."""

    source_key = "mock"
    display_name = "Mock Development Jobs"
    source_type = "mock"
    supports_auto_apply = True
    estimated_cost_per_request_usd = 0.0

    def is_configured(self, settings: Settings) -> bool:
        return settings.enable_mock_job_source

    def search(
        self,
        query: JobSearchQuery,
        variations: list[str],
        max_results: int,
    ) -> tuple[list[NormalizedJobRecord], int]:
        ref_now = now_ist()
        yesterday = ref_now - timedelta(days=1)
        two_days_ago = ref_now - timedelta(days=2)

        sample_catalog = [
            {
                "id": "mock-gh-101",
                "company": "Sarvam Vector Labs",
                "title": "AI Engineer",
                "location": "Bengaluru, India",
                "emp": "Full-time",
                "exp": "2-5 years",
                "salary": "INR 22-32 LPA",
                "url": "https://boards.greenhouse.io/sarvamvector/jobs/101?utm_source=mock",
                "posted": ref_now.isoformat(),
                "pub": "Greenhouse",
                "desc": "Build production LLM, RAG, FastAPI, Python, and PostgreSQL pipelines with 2-5 years experience.",
            },
            {
                "id": "mock-lv-102",
                "company": "Krutrim Cloud Systems",
                "title": "GenAI Engineer",
                "location": "Hyderabad, India",
                "emp": "Full-time",
                "exp": "1-4 years",
                "salary": "INR 18-28 LPA",
                "url": "https://jobs.lever.co/krutrimcloud/102",
                "posted": yesterday.isoformat(),
                "pub": "Lever",
                "desc": "Design LangGraph agent workflows, PyTorch inference services, and AWS/Docker deployments.",
            },
            {
                "id": "mock-li-103",
                "company": "Deccan FinTech AI",
                "title": "LLM Engineer",
                "location": "Remote, India",
                "emp": "Full-time",
                "exp": "2-6 years",
                "salary": "INR 24-35 LPA",
                "url": "https://www.linkedin.com/jobs/view/mock-103",
                "posted": ref_now.isoformat(),
                "pub": "LinkedIn",
                "desc": "Develop multi-agent LLM orchestration, vector databases, and Python microservices.",
            },
            {
                "id": "mock-nk-104",
                "company": "Indus Analytics Pvt Ltd",
                "title": "Python AI Engineer",
                "location": "Pune, India",
                "emp": "Full-time",
                "exp": "1-3 years",
                "salary": "INR 14-20 LPA",
                "url": "https://www.naukri.com/job-listings-mock-104",
                "posted": two_days_ago.isoformat(),
                "pub": "Naukri",
                "desc": "Implement FastAPI backends, Scikit-Learn models, and Hugging Face NLP pipelines.",
            },
            {
                "id": "mock-ash-105",
                "company": "Aether Autonomous",
                "title": "ML Engineer",
                "location": "Chennai, India",
                "emp": "Contract",
                "exp": "3-6 years",
                "salary": "INR 20-30 LPA",
                "url": "https://jobs.ashbyhq.com/aether/mock-105",
                "posted": "recently posted",  # Intentionally vague -> DATE_UNVERIFIED
                "pub": "Ashby",
                "desc": "Train PyTorch vision and LLM models using Docker, Kubernetes, and MLOps.",
            },
            {
                "id": "mock-in-106",
                "company": "BayData Insights",
                "title": "Data Scientist",
                "location": "Mumbai, India",
                "emp": "Full-time",
                "exp": "2-5 years",
                "salary": "INR 16-25 LPA",
                "url": "https://in.indeed.com/viewjob?jk=mock106",
                "posted": yesterday.isoformat(),
                "pub": "Indeed",
                "desc": "Statistical modeling, Python, SQL, Pandas, and GenAI copilots.",
            },
            # Intentional duplicate of mock-gh-101 from another aggregator to test dedup
            {
                "id": "mock-dup-107",
                "company": "Sarvam Vector Labs",
                "title": "AI Engineer",
                "location": "Bengaluru, India",
                "emp": "Full-time",
                "exp": "2-5 years",
                "salary": "INR 22-32 LPA",
                "url": "https://boards.greenhouse.io/sarvamvector/jobs/101?ref=aggregator",
                "posted": "recently",
                "pub": "LinkedIn",
                "desc": "Duplicate syndicated listing for deduplication verification.",
            },
        ]

        title_terms = [t.lower() for t in variations]
        records: list[NormalizedJobRecord] = []
        for item in sample_catalog:
            if len(records) >= max_results:
                break
            if title_terms and not any(
                any(word in item["title"].lower() for word in term.split()) for term in title_terms
            ):
                continue
            records.append(
                self.build_record(
                    external_job_id=item["id"],
                    source_name=self.source_key,
                    company_name=item["company"],
                    title=item["title"],
                    location=item["location"],
                    employment_type=item["emp"],
                    description=item["desc"],
                    original_url=item["url"],
                    raw_posted_at=item["posted"],
                    salary_text=item["salary"],
                    experience_req=item["exp"],
                    publisher=item["pub"],
                    is_mock=True,
                    raw_payload=item,
                )
            )
        return records, 1
