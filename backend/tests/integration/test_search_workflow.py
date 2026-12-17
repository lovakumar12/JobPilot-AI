"""Integration tests for Phase 3 Job Discovery API and LangGraph workflow."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.system import ApiUsage, SystemSetting
from tests.conftest import TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD


def _auth_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_discovery_sources_preferences_estimate_and_langgraph_run(client: TestClient, db_session_factory) -> None:
    headers = _auth_headers(client)

    sources_resp = client.get("/api/v1/search/sources", headers=headers)
    assert sources_resp.status_code == 200
    source_keys = {s["source_key"] for s in sources_resp.json()}
    assert {"jsearch", "serpapi", "adzuna", "greenhouse", "lever", "mock"}.issubset(source_keys)

    pref_resp = client.put(
        "/api/v1/search/preferences",
        headers=headers,
        json={
            "titles": ["AI Engineer", "GenAI Engineer"],
            "min_experience": 1.0,
            "max_experience": 5.0,
            "locations": ["Bengaluru", "Hyderabad", "Pune", "Remote"],
            "date_filter": "last_3_days",
            "employment_types": ["Full-time"],
            "target_count": 50,
        },
    )
    assert pref_resp.status_code == 200
    assert pref_resp.json()["target_count"] == 50

    estimate_resp = client.post(
        "/api/v1/search/estimate",
        headers=headers,
        json={
            "titles": ["AI Engineer"],
            "locations": ["Bengaluru", "Hyderabad", "Pune", "Remote"],
            "date_filter": "last_3_days",
            "employment_types": ["Full-time"],
            "target_count": 50,
            "include_mock": True,
        },
    )
    assert estimate_resp.status_code == 200
    assert "AI Engineer" in estimate_resp.json()["title_variations"]

    run_resp = client.post(
        "/api/v1/search/runs",
        headers=headers,
        json={
            "titles": ["AI Engineer", "GenAI Engineer"],
            "min_experience": 1.0,
            "max_experience": 5.0,
            "locations": ["Bengaluru", "Hyderabad", "Pune", "Remote"],
            "date_filter": "last_3_days",
            "employment_types": ["Full-time"],
            "target_count": 50,
            "include_mock": True,
            "include_unverified_dates": True,
            "run_sync": True,
        },
    )
    assert run_resp.status_code == 201
    run_data = run_resp.json()
    assert run_data["status"] == "completed"
    assert run_data["progress_pct"] == 100
    assert run_data["total_saved"] >= 3
    # Duplicate mock-dup-107 should be removed during deduplication
    assert run_data["total_deduplicated"] <= run_data["total_fetched"]

    jobs_resp = client.get("/api/v1/search/jobs", headers=headers)
    assert jobs_resp.status_code == 200
    jobs = jobs_resp.json()
    assert len(jobs) >= 3
    assert all(job["is_mock"] is True for job in jobs)

    # Filtering by include_mock=false hides mock listings clearly
    live_only_resp = client.get("/api/v1/search/jobs?include_mock=false", headers=headers)
    assert live_only_resp.status_code == 200
    assert live_only_resp.json() == []

    # Second identical run hits search cache cleanly
    cached_run_resp = client.post(
        "/api/v1/search/runs",
        headers=headers,
        json={
            "titles": ["AI Engineer", "GenAI Engineer"],
            "min_experience": 1.0,
            "max_experience": 5.0,
            "locations": ["Bengaluru", "Hyderabad", "Pune", "Remote"],
            "date_filter": "last_3_days",
            "employment_types": ["Full-time"],
            "target_count": 50,
            "include_mock": True,
            "include_unverified_dates": True,
            "run_sync": True,
        },
    )
    assert cached_run_resp.status_code == 201
    assert "cached" in cached_run_resp.json()["current_step"].lower()

    with db_session_factory() as db:
        usage_rows = db.scalars(select(ApiUsage)).all()
        assert len(usage_rows) >= 1

        # Emergency cost stop blocks subsequent forced runs
        db.add(SystemSetting(setting_key="default", emergency_cost_stop=True))
        db.commit()

    blocked_resp = client.post(
        "/api/v1/search/runs",
        headers=headers,
        json={
            "titles": ["AI Engineer"],
            "locations": ["Bengaluru"],
            "force_refresh": True,
            "run_sync": True,
        },
    )
    assert blocked_resp.status_code == 201
    assert blocked_resp.json()["status"] == "failed"
    assert "Emergency cost stop" in blocked_resp.json()["error_message"]
