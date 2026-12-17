"""Integration tests for health, auth, security headers, and Alembic migration."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app.core.config import Settings
from app.main import create_app
from tests.conftest import TEST_ADMIN_EMAIL, TEST_ADMIN_PASSWORD


def test_health_and_readiness_endpoints(client: TestClient) -> None:
    liveness = client.get("/api/v1/health")
    assert liveness.status_code == 200
    body = liveness.json()
    assert body["status"] == "ok"
    assert body["service"] == "JobPilot AI"
    assert liveness.headers["x-content-type-options"] == "nosniff"
    assert liveness.headers["x-frame-options"] == "DENY"

    readiness = client.get("/api/v1/health/ready")
    assert readiness.status_code == 200
    assert readiness.json()["status"] == "ready"
    assert readiness.json()["database"] == "connected"


def test_login_and_me_flow(client: TestClient) -> None:
    unauthenticated = client.get("/api/v1/auth/me")
    assert unauthenticated.status_code == 401

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert login_resp.status_code == 200
    token_data = login_resp.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["access_token"]

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    me = me_resp.json()
    assert me["email"] == TEST_ADMIN_EMAIL
    assert me["role"] == "owner"
    assert me["auto_apply_enabled"] is False


def test_login_rejects_bad_password_and_rate_limits(client: TestClient) -> None:
    for _ in range(5):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": TEST_ADMIN_EMAIL, "password": "wrong-password"},
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert blocked.status_code == 429


def test_login_returns_503_when_admin_hash_missing(db_session_factory) -> None:
    settings = Settings(
        app_env="test",
        app_secret_key="test-secret-key-with-at-least-thirty-two-characters",
        admin_email=TEST_ADMIN_EMAIL,
        admin_password_hash="",
    )
    app = create_app(settings_override=settings, session_factory_override=db_session_factory)
    with TestClient(app) as unconfigured_client:
        resp = unconfigured_client.post(
            "/api/v1/auth/login",
            json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
        )
        assert resp.status_code == 503


def test_alembic_upgrade_creates_system_settings_table(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite+pysqlite:///{db_file.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[2]

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url)
    try:
        tables = inspect(engine).get_table_names()
        assert "system_settings" in tables
        assert "alembic_version" in tables
    finally:
        engine.dispose()
