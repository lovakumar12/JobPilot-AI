"""Unit tests for Asia/Kolkata date verification, dedup, and discovery adapters."""

from datetime import UTC, datetime, timedelta
import json

import httpx

from app.services.discovery import (
    DATE_UNVERIFIED,
    DATE_VERIFIED,
    IST,
    JobSearchQuery,
    canonicalize_url,
    deduplicate_jobs,
    generate_title_variations,
    is_within_freshness_window,
    parse_publication_date_ist,
)
from app.services.discovery.adapters import (
    AdzunaAdapter,
    GreenhouseAdapter,
    JSearchAdapter,
    LeverAdapter,
    SerpApiAdapter,
)
from app.services.discovery.adapters.base import JobSourceAdapter


def test_parse_publication_date_ist_and_vague_phrase_rejection() -> None:
    ref_now = datetime(2026, 12, 16, 15, 30, tzinfo=IST)

    # UTC timestamp near midnight -> next calendar day in Asia/Kolkata
    dt, status = parse_publication_date_ist("2026-12-15T20:00:00Z", reference_now_ist=ref_now)
    assert status == DATE_VERIFIED
    assert dt is not None
    assert dt.tzinfo == IST
    assert dt.date().isoformat() == "2026-12-16"

    for vague in ("recently posted", "30+ days ago", "a few days ago", "ongoing", ""):
        v_dt, v_status = parse_publication_date_ist(vague, reference_now_ist=ref_now)
        assert v_dt is None
        assert v_status == DATE_UNVERIFIED


def test_freshness_windows_today_yesterday_last_3_days() -> None:
    ref_now = datetime(2026, 12, 16, 12, 0, tzinfo=IST)
    today_dt = datetime(2026, 12, 16, 9, 0, tzinfo=IST)
    yesterday_dt = datetime(2026, 12, 15, 18, 0, tzinfo=IST)
    two_days_ago_dt = datetime(2026, 12, 14, 10, 0, tzinfo=IST)
    five_days_ago_dt = datetime(2026, 12, 11, 10, 0, tzinfo=IST)

    assert is_within_freshness_window(today_dt, "today", reference_now_ist=ref_now) is True
    assert is_within_freshness_window(yesterday_dt, "today", reference_now_ist=ref_now) is False
    assert is_within_freshness_window(yesterday_dt, "yesterday", reference_now_ist=ref_now) is True
    assert is_within_freshness_window(two_days_ago_dt, "last_3_days", reference_now_ist=ref_now) is True
    assert is_within_freshness_window(five_days_ago_dt, "last_3_days", reference_now_ist=ref_now) is False


def test_title_variations_canonical_url_and_dedup_priority() -> None:
    variations = generate_title_variations(["AI Engineer"], max_variations=4)
    assert variations[0] == "AI Engineer"
    assert "GenAI Engineer" in variations

    assert (
        canonicalize_url("https://boards.greenhouse.io/acme/jobs/123/?utm_source=linkedin&ref=abc")
        == "https://boards.greenhouse.io/acme/jobs/123"
    )

    agg_dup = JobSourceAdapter.build_record(
        external_job_id="agg-1",
        source_name="jsearch",
        company_name="Acme Technologies Pvt Ltd",
        title="AI Engineer",
        location="Bengaluru, India",
        employment_type="Full-time",
        description="Python AI",
        original_url="https://www.linkedin.com/jobs/view/99",
        raw_posted_at="recently",
        publisher="LinkedIn",
    )
    direct_gh = JobSourceAdapter.build_record(
        external_job_id="gh-1",
        source_name="greenhouse",
        company_name="Acme",
        title="AI Engineer",
        location="Bengaluru, India",
        employment_type="Full-time",
        description="Python AI",
        original_url="https://boards.greenhouse.io/acme/jobs/1",
        raw_posted_at=datetime.now(UTC).isoformat(),
        publisher="Greenhouse",
    )

    unique = deduplicate_jobs([agg_dup, direct_gh])
    assert len(unique) == 1
    assert unique[0].source_name == "greenhouse"
    assert unique[0].date_verification_status == DATE_VERIFIED


def test_jsearch_serpapi_adzuna_greenhouse_lever_adapters_with_mock_http() -> None:
    query = JobSearchQuery(titles=["AI Engineer"], locations=["Bengaluru"], greenhouse_boards=["acme"], lever_companies=["beta"])

    # JSearch mock
    jsearch_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "data": [
                    {
                        "job_id": "js-1",
                        "employer_name": "Nova AI",
                        "job_title": "AI Engineer",
                        "job_city": "Bengaluru",
                        "job_country": "IN",
                        "job_employment_type": "FULLTIME",
                        "job_description": "3+ years Python",
                        "job_apply_link": "https://www.naukri.com/job-123",
                        "job_posted_at_datetime_utc": "2026-12-16T08:00:00Z",
                        "job_publisher": "Naukri",
                    }
                ]
            }
            if req.url.params.get("page") == "1"
            else {"data": []},
        )
    )
    js_jobs, js_reqs = JSearchAdapter(api_key="test-key", client=httpx.Client(transport=jsearch_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert js_reqs >= 1
    assert len(js_jobs) == 1
    assert js_jobs[0].origin_platform == "Naukri"

    # SerpApi mock
    serp_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "jobs_results": [
                    {
                        "job_id": "serp-1",
                        "company_name": "Orbit Labs",
                        "title": "AI Engineer",
                        "location": "Bengaluru, India",
                        "description": "LangGraph & FastAPI",
                        "detected_extensions": {"posted_at": "2 hours ago", "schedule_type": "Full-time"},
                        "apply_options": [{"title": "Apply on Indeed", "link": "https://in.indeed.com/viewjob?jk=1"}],
                    }
                ]
            },
        )
    )
    serp_jobs, _ = SerpApiAdapter(api_key="serp-key", client=httpx.Client(transport=serp_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(serp_jobs) == 1
    assert serp_jobs[0].origin_platform == "Indeed"
    assert serp_jobs[0].date_verification_status == DATE_VERIFIED

    # Adzuna mock
    adzuna_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "adz-1",
                        "title": "AI Engineer",
                        "company": {"display_name": "DataWave"},
                        "location": {"display_name": "Bengaluru"},
                        "description": "Python ML",
                        "redirect_url": "https://www.adzuna.in/details/1",
                        "created": "2026-12-16T06:00:00Z",
                    }
                ]
            },
        )
    )
    adz_jobs, _ = AdzunaAdapter(app_id="id", api_key="key", client=httpx.Client(transport=adzuna_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(adz_jobs) == 1

    # Greenhouse mock
    gh_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 555,
                        "title": "AI Engineer",
                        "location": {"name": "Remote, India"},
                        "content": "Build LLM systems",
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/555",
                        "first_published": "2026-12-16T05:00:00Z",
                    }
                ]
            },
        )
    )
    gh_jobs, _ = GreenhouseAdapter(board_tokens=["acme"], client=httpx.Client(transport=gh_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(gh_jobs) == 1
    assert gh_jobs[0].application_method == "ats_api"

    # Lever mock
    lv_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            content=json.dumps(
                [
                    {
                        "id": "lv-99",
                        "text": "Senior AI Engineer",
                        "categories": {"location": "Bengaluru", "commitment": "Full-time"},
                        "descriptionPlain": "Python and PyTorch",
                        "hostedUrl": "https://jobs.lever.co/beta/lv-99",
                        "createdAt": int(datetime(2026, 12, 16, 4, 0, tzinfo=UTC).timestamp() * 1000),
                    }
                ]
            ).encode("utf-8"),
        )
    )
    lv_jobs, _ = LeverAdapter(company_slugs=["beta"], client=httpx.Client(transport=lv_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(lv_jobs) == 1
    assert lv_jobs[0].application_method == "ats_api"
