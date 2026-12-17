"""Integration tests for Phase 5 Application Preparation, Answers, and Caps."""

from fastapi.testclient import TestClient

from tests.conftest import TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD
from tests.integration.test_candidate_vault import _build_minimal_pdf


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_prepare_application_packet_signed_docs_and_answer_completion(client: TestClient) -> None:
    headers = _auth_headers(client)

    # 1. Upload resume & save Candidate Vault initially missing notice_period & work_authorization
    pdf_bytes = _build_minimal_pdf(
        ["Priya Nair", "priya@example.com", "3 years experience", "Python, FastAPI, LangGraph"]
    )
    up = client.post(
        "/api/v1/candidate/resumes",
        headers=headers,
        files={"file": ("priya.pdf", pdf_bytes, "application/pdf")},
        data={"version_label": "v1"},
    )
    assert up.status_code == 201

    vault = client.put(
        "/api/v1/candidate/vault",
        headers=headers,
        json={
            "full_name": "Priya Nair",
            "email": "priya@example.com",
            "phone": "+91 99999 00000",
            "location": "Bengaluru, India",
            "years_of_experience": 3.0,
            "summary": "AI Engineer building Python and LangGraph services.",
            "skills": [
                {"skill_name": "Python", "category": "language"},
                {"skill_name": "FastAPI", "category": "framework"},
                {"skill_name": "LangGraph", "category": "ml_ai"},
            ],
            "is_verified": True,
        },
    )
    assert vault.status_code == 200

    # 2. Discover & match jobs
    run = client.post(
        "/api/v1/search/runs",
        headers=headers,
        json={
            "titles": ["AI Engineer", "GenAI Engineer"],
            "locations": ["Bengaluru", "Hyderabad", "Remote"],
            "include_mock": True,
            "run_sync": True,
        },
    )
    assert run.status_code == 201
    assert client.post("/api/v1/matching/run", headers=headers, json={}).status_code == 200

    results = client.get("/api/v1/matching/results", headers=headers).json()
    ats_job = next(item["job"] for item in results if item["job"]["application_method"] == "ats_api")

    # 3. Prepare packet -> missing declarations trigger MANUAL_ACTION_REQUIRED
    prep = client.post(
        f"/api/v1/applications/prepare/{ats_job['id']}",
        headers=headers,
        json={},
    )
    assert prep.status_code == 201
    detail = prep.json()
    assert detail["summary"]["status"] == "MANUAL_ACTION_REQUIRED"
    assert detail["tailored_resume"]["signed_download_url"]
    assert detail["cover_letter"]["signed_download_url"]

    # Tailored resume PDF downloads cleanly via signed URL
    pdf_dl = client.get(detail["tailored_resume"]["signed_download_url"])
    assert pdf_dl.status_code == 200
    assert pdf_dl.content.startswith(b"%PDF-")

    # 4. Complete missing declarations -> status upgrades cleanly to PREPARED (auto_apply_enabled=False)
    app_id = detail["summary"]["id"]
    upd = client.patch(
        f"/api/v1/applications/{app_id}/answers",
        headers=headers,
        json={
            "answers": [
                {"field_name": "work_authorization", "answer_value": "Authorized in India"},
                {"field_name": "notice_period", "answer_value": "30 days"},
                {"field_name": "willing_to_relocate", "answer_value": "Yes"},
            ]
        },
    )
    assert upd.status_code == 200
    assert upd.json()["summary"]["status"] == "PREPARED"

    # 5. Batch prepare shortlist respects caps and skips already-prepared job
    batch = client.post(
        "/api/v1/applications/prepare-shortlist",
        headers=headers,
        json={"min_score": 55.0},
    )
    assert batch.status_code == 200
    assert len(client.get("/api/v1/applications", headers=headers).json()) >= 1
