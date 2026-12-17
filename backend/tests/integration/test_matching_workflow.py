"""Integration tests for Phase 4 Matching Engine endpoints and LLM cap enforcement."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.services.llm import LLMProvider, LLMResult
from app.agents.matching_graph import run_matching_workflow
from tests.conftest import TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD


class _CountingFakeLLM(LLMProvider):
    provider_name = "gemini"

    def __init__(self) -> None:
        self.calls = 0

    def generate_text(self, prompt: str, system_instruction: str = "") -> LLMResult:
        self.calls += 1
        return LLMResult(
            text="Strong Python and GenAI alignment; missing Kubernetes cloud exposure.",
            input_tokens=100,
            output_tokens=20,
            estimated_cost_usd=0.0002,
            provider="gemini",
        )

    def generate_json(self, prompt: str, system_instruction: str = "") -> LLMResult:
        return LLMResult(text="{}", parsed_json={}, provider="gemini")


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_matching_workflow_scores_filters_and_persists(client: TestClient, db_session_factory, test_settings: Settings) -> None:
    headers = _auth_headers(client)

    # Save verified Candidate Vault
    vault_resp = client.put(
        "/api/v1/candidate/vault",
        headers=headers,
        json={
            "full_name": "Aarav Sharma",
            "email": "aarav@example.com",
            "location": "Bengaluru, India",
            "years_of_experience": 3.0,
            "summary": "AI Engineer building RAG, LLM, FastAPI, PyTorch, and LangGraph systems.",
            "skills": [
                {"skill_name": "Python", "category": "language"},
                {"skill_name": "FastAPI", "category": "framework"},
                {"skill_name": "LangGraph", "category": "ml_ai"},
                {"skill_name": "PyTorch", "category": "ml_ai"},
                {"skill_name": "PostgreSQL", "category": "database"},
                {"skill_name": "RAG", "category": "ml_ai"},
                {"skill_name": "LLMs", "category": "ml_ai"},
                {"skill_name": "AWS", "category": "cloud"},
                {"skill_name": "Docker", "category": "cloud"},
            ],
            "is_verified": True,
        },
    )
    assert vault_resp.status_code == 200

    # Discover mock jobs
    run_resp = client.post(
        "/api/v1/search/runs",
        headers=headers,
        json={
            "titles": ["AI Engineer", "GenAI Engineer", "LLM Engineer"],
            "min_experience": 1.0,
            "max_experience": 5.0,
            "locations": ["Bengaluru", "Hyderabad", "Pune", "Remote"],
            "date_filter": "last_3_days",
            "employment_types": ["Full-time"],
            "include_mock": True,
            "include_unverified_dates": True,
            "run_sync": True,
        },
    )
    assert run_resp.status_code == 201

    # Update configurable weights (validates sum = 1.0)
    bad_weights = client.put(
        "/api/v1/matching/weights",
        headers=headers,
        json={
            "weight_skills": 0.5,
            "weight_experience": 0.5,
            "weight_responsibilities": 0.5,
            "weight_projects_domain": 0.0,
            "weight_preferences": 0.0,
        },
    )
    assert bad_weights.status_code == 422

    ok_weights = client.put(
        "/api/v1/matching/weights",
        headers=headers,
        json={
            "weight_skills": 0.35,
            "weight_experience": 0.25,
            "weight_responsibilities": 0.20,
            "weight_projects_domain": 0.10,
            "weight_preferences": 0.10,
        },
    )
    assert ok_weights.status_code == 200

    # Run matching endpoint
    match_resp = client.post(
        "/api/v1/matching/run",
        headers=headers,
        json={"use_llm_enrichment": False},
    )
    assert match_resp.status_code == 200
    summary = match_resp.json()
    assert summary["evaluated_count"] >= 3
    assert summary["llm_calls_used"] == 0

    results_resp = client.get("/api/v1/matching/results", headers=headers)
    assert results_resp.status_code == 200
    items = results_resp.json()
    assert len(items) >= 1
    first = items[0]
    assert first["match"] is not None
    assert first["match"]["category"] != "Excluded"

    job_id = first["job"]["id"]
    detail_resp = client.get(f"/api/v1/matching/jobs/{job_id}", headers=headers)
    assert detail_resp.status_code == 200
    assert detail_resp.json()["match"]["total_score"] == first["match"]["total_score"]

    # Verify LLM shortlist enrichment respects max_ai_evals_per_search cap
    capped_settings = test_settings.model_copy(update={"max_ai_evals_per_search": 1})
    fake_llm = _CountingFakeLLM()
    with db_session_factory() as db:
        capped_summary = run_matching_workflow(
            db=db,
            settings=capped_settings,
            use_llm_enrichment=True,
            llm_override=fake_llm,
        )
        assert capped_summary["llm_calls_used"] <= 1
        assert fake_llm.calls <= 1
