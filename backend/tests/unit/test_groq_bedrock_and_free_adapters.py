"""Unit tests for Groq/Bedrock LLM providers and zero-credit-card job adapters."""

from unittest.mock import MagicMock

import httpx

from app.core.config import Settings
from app.services.discovery.adapters import (
    ArbeitnowAdapter,
    AshbyAdapter,
    HimalayasAdapter,
    JobicyAdapter,
    RemoteOKAdapter,
    RemotiveAdapter,
    SerperAdapter,
    TheMuseAdapter,
)
from app.services.discovery.dedup import (
    JobSearchQuery,
    matches_hard_preferences,
    title_matches_variations,
)
from app.services.llm import BedrockProvider, GroqProvider, get_llm_provider


def test_groq_and_bedrock_providers_and_factory() -> None:
    groq_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"summary": "Strong Python fit"}'}}],
                "usage": {"prompt_tokens": 200, "completion_tokens": 50},
            },
        )
    )
    groq = GroqProvider(
        api_key="gsk-test-key",
        model="llama-3.3-70b-versatile",
        client=httpx.Client(transport=groq_transport),
    )
    res = groq.generate_json("Summarize fit")
    assert res.provider == "groq"
    assert res.parsed_json == {"summary": "Strong Python fit"}
    assert res.estimated_cost_usd > 0

    mock_bedrock_client = MagicMock()
    mock_bedrock_client.converse.return_value = {
        "output": {"message": {"content": [{"text": "Concise cover letter"}]}},
        "usage": {"inputTokens": 300, "outputTokens": 100},
    }
    bedrock = BedrockProvider(
        model_id="amazon.nova-micro-v1:0",
        region="us-east-1",
        bedrock_client=mock_bedrock_client,
    )
    b_res = bedrock.generate_text("Write cover letter")
    assert b_res.provider == "bedrock"
    assert b_res.text == "Concise cover letter"
    assert b_res.estimated_cost_usd > 0

    s_groq = Settings(llm_provider="groq", groq_api_key="gsk-real", app_secret_key="x" * 32)
    assert isinstance(get_llm_provider(s_groq), GroqProvider)

    s_bedrock = Settings(
        llm_provider="bedrock",
        aws_access_key_id="AKIA_TEST",
        aws_secret_access_key="secret",
        app_secret_key="x" * 32,
    )
    assert isinstance(get_llm_provider(s_bedrock), BedrockProvider)


def test_free_no_credit_card_adapters_with_mock_http() -> None:
    query = JobSearchQuery(titles=["AI Engineer"], locations=["Remote", "Bengaluru"])

    remotive_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 101,
                        "title": "AI Engineer",
                        "company_name": "RemoteLab",
                        "candidate_required_location": "Worldwide / Remote",
                        "job_type": "full_time",
                        "description": "Python FastAPI",
                        "url": "https://remotive.com/remote-jobs/software-dev/ai-101",
                        "publication_date": "2026-12-17T05:00:00",
                    }
                ]
            },
        )
    )
    rem_jobs, _ = RemotiveAdapter(client=httpx.Client(transport=remotive_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(rem_jobs) == 1
    assert rem_jobs[0].source_name == "remotive"

    arbeit_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "data": [
                    {
                        "slug": "ai-eng-1",
                        "title": "AI Engineer",
                        "company_name": "EuroTech",
                        "remote": True,
                        "job_types": ["Full-time"],
                        "description": "LLM & Python",
                        "url": "https://www.arbeitnow.com/jobs/companies/eurotech/ai-eng-1",
                        "created_at": 1797480000,
                    }
                ]
            }
            if req.url.params.get("page") == "1"
            else {"data": []},
        )
    )
    arb_jobs, _ = ArbeitnowAdapter(client=httpx.Client(transport=arbeit_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(arb_jobs) == 1
    assert arb_jobs[0].source_name == "arbeitnow"

    muse_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": 88,
                        "name": "Senior AI Engineer",
                        "company": {"name": "MuseAI"},
                        "locations": [{"name": "Bengaluru, India"}],
                        "contents": "Python ML",
                        "refs": {"landing_page": "https://www.themuse.com/jobs/museai/88"},
                        "publication_date": "2026-12-17T04:00:00Z",
                    }
                ]
            }
            if req.url.params.get("page") == "1"
            else {"results": []},
        )
    )
    muse_jobs, _ = TheMuseAdapter(client=httpx.Client(transport=muse_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(muse_jobs) == 1

    ashby_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": "ash-1",
                        "title": "AI Engineer",
                        "location": "Remote",
                        "isRemote": True,
                        "employmentType": "FullTime",
                        "publishedAt": "2026-12-17T03:00:00Z",
                        "applyUrl": "https://jobs.ashbyhq.com/cohere/ash-1/application",
                        "descriptionPlain": "Build RAG systems",
                        "compensationTierSummary": "$160k",
                    }
                ]
            },
        )
    )
    ash_jobs, _ = AshbyAdapter(board_slugs=["cohere"], client=httpx.Client(transport=ashby_transport)).search(
        query, ["AI Engineer"], 10
    )
    assert len(ash_jobs) == 1
    assert ash_jobs[0].application_method == "public_form"

    serper_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "organic": [
                    {
                        "title": "AI Engineer - Anthropic",
                        "link": "https://boards.greenhouse.io/anthropic/jobs/999",
                        "snippet": "Python and LLM systems in Bengaluru.",
                        "date": "1 day ago",
                    }
                ]
            },
        )
    )
    serper_jobs, _ = SerperAdapter(
        api_key="serper-key",
        client=httpx.Client(transport=serper_transport),
    ).search(query, ["AI Engineer"], 10)
    assert len(serper_jobs) >= 1
    assert serper_jobs[0].origin_platform == "Greenhouse"
    assert serper_jobs[0].application_method == "ats_api"


def test_remoteok_jobicy_himalayas_and_relevance_filters() -> None:
    query = JobSearchQuery(
        titles=["ML Engineer", "AI Engineer", "GenAI Engineer"],
        locations=["Bengaluru", "Remote"],
    )

    assert title_matches_variations("Senior AI Engineer", ["ML Engineer", "AI Engineer"]) is True
    assert title_matches_variations("Senior Sales Engineer - Majors", ["ML Engineer", "AI Engineer"]) is False

    rok_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json=[
                {"legal": "disclaimer"},
                {
                    "id": "rok-1",
                    "position": "Staff AI Engineer",
                    "company": "VectorCloud",
                    "location": "Worldwide",
                    "date": "2026-12-17T06:00:00Z",
                    "description": "Python RAG LLM systems",
                    "apply_url": "https://remoteok.com/remote-jobs/rok-1",
                    "salary_min": 120000,
                    "salary_max": 160000,
                },
                {
                    "id": "rok-2",
                    "position": "Account Executive",
                    "company": "SalesCo",
                    "location": "Worldwide",
                    "date": "2026-12-17T06:00:00Z",
                },
            ],
        )
    )
    rok_jobs, _ = RemoteOKAdapter(client=httpx.Client(transport=rok_transport)).search(
        query, ["ML Engineer", "AI Engineer"], 10
    )
    assert len(rok_jobs) == 1
    assert rok_jobs[0].title == "Staff AI Engineer"
    assert matches_hard_preferences(rok_jobs[0], query) is True

    jobicy_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 44,
                        "jobTitle": "Generative AI Engineer",
                        "companyName": "OpenAgent",
                        "jobGeo": "Bangalore, India",
                        "jobType": ["Full-time"],
                        "jobDescription": "Build LLM agents",
                        "url": "https://jobicy.com/jobs/44",
                        "pubDate": "2026-12-17T04:00:00Z",
                    }
                ]
            },
        )
    )
    jcy_jobs, _ = JobicyAdapter(client=httpx.Client(transport=jobicy_transport)).search(
        query, ["GenAI Engineer"], 10
    )
    assert len(jcy_jobs) == 1
    assert matches_hard_preferences(jcy_jobs[0], query) is True

    him_transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "guid": "him-1",
                        "title": "Machine Learning Engineer",
                        "companyName": "DeepWave",
                        "locationRestrictions": [],
                        "employmentType": "Full Time",
                        "description": "PyTorch and Python",
                        "applicationLink": "https://jobs.lever.co/deepwave/12345678-1234-1234-1234-123456789012",
                        "pubDate": 1797480000,
                    }
                ]
            }
            if req.url.params.get("offset") == "0"
            else {"jobs": []},
        )
    )
    him_jobs, _ = HimalayasAdapter(client=httpx.Client(transport=him_transport)).search(
        query, ["ML Engineer"], 10
    )
    assert len(him_jobs) == 1
    assert him_jobs[0].origin_platform == "Lever"
    assert matches_hard_preferences(him_jobs[0], query) is True
