"""Integration tests for Phase 7 Tracking, Export, History, Cost Usage, Settings & Security."""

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


def test_tracking_export_history_cost_settings_and_security(client: TestClient) -> None:
    headers = _auth_headers(client)

    pdf_bytes = _build_minimal_pdf(["Priya Nair", "priya@example.com", "3 years experience", "Python FastAPI LangGraph"])
    assert (
        client.post(
            "/api/v1/candidate/resumes",
            headers=headers,
            files={"file": ("priya.pdf", pdf_bytes, "application/pdf")},
            data={"version_label": "AI v1"},
        ).status_code
        == 201
    )
    assert (
        client.put(
            "/api/v1/candidate/vault",
            headers=headers,
            json={
                "full_name": "Priya Nair",
                "email": "priya@example.com",
                "location": "Bengaluru, India",
                "years_of_experience": 3.0,
                "work_authorization": "Authorized in India",
                "notice_period": "30 days",
                "willing_to_relocate": True,
                "skills": [{"skill_name": "Python", "category": "language"}],
                "is_verified": True,
            },
        ).status_code
        == 200
    )

    assert (
        client.post(
            "/api/v1/search/runs",
            headers=headers,
            json={"titles": ["AI Engineer", "GenAI Engineer"], "locations": ["Bengaluru", "Hyderabad"], "include_mock": True, "run_sync": True},
        ).status_code
        == 201
    )
    assert client.post("/api/v1/matching/run", headers=headers, json={}).status_code == 200
    assert client.post("/api/v1/applications/prepare-shortlist", headers=headers, json={"min_score": 55.0}).status_code == 200

    # Sorting & status transition (WITHDRAWN)
    apps = client.get("/api/v1/applications?sort_by=match_score&sort_dir=desc", headers=headers).json()
    assert len(apps) >= 1
    first_id = apps[0]["id"]
    upd_status = client.patch(
        f"/api/v1/applications/{first_id}/status",
        headers=headers,
        json={"status": "WITHDRAWN", "notes": "Role closed"},
    )
    assert upd_status.status_code == 200
    assert upd_status.json()["summary"]["status"] == "WITHDRAWN"

    # CSV and Excel exports
    csv_resp = client.get("/api/v1/applications/export?format=csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "WITHDRAWN" in csv_resp.text

    xlsx_resp = client.get("/api/v1/applications/export?format=xlsx", headers=headers)
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content[:2] == b"PK"

    # History & Dashboard Metrics
    hist = client.get("/api/v1/applications/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) >= 1

    metrics = client.get("/api/v1/applications/dashboard-metrics", headers=headers)
    assert metrics.status_code == 200
    assert metrics.json()["jobs_discovered_today"] >= 1

    # Settings & API Usage
    put_settings = client.put(
        "/api/v1/settings",
        headers=headers,
        json={
            "auto_apply_enabled": True,
            "emergency_cost_stop": False,
            "max_results_per_search": 80,
            "max_ai_evals_per_search": 15,
            "max_tailored_resumes_per_search": 8,
            "daily_application_limit": 12,
            "daily_api_budget_usd": 2.0,
            "monthly_api_budget_usd": 15.0,
            "weight_skills": 0.30,
            "weight_experience": 0.25,
            "weight_responsibilities": 0.20,
            "weight_projects_domain": 0.15,
            "weight_preferences": 0.10,
        },
    )
    assert put_settings.status_code == 200
    assert put_settings.json()["daily_application_limit"] == 12

    usage = client.get("/api/v1/settings/usage", headers=headers)
    assert usage.status_code == 200
    assert "monthly_spend_usd" in usage.json()

    # Security status never exposes secret values + backup works
    sec = client.get("/api/v1/security/status", headers=headers)
    assert sec.status_code == 200
    sec_json = sec.json()
    assert sec_json["password_hashing"] == "Argon2id"
    assert "app_secret_key" not in sec_json

    backup = client.get("/api/v1/security/backup", headers=headers)
    assert backup.status_code == 200
    assert backup.json()["candidate_profile"]["full_name"] == "Priya Nair"
