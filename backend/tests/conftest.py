"""Pytest fixtures for Phase 1 backend unit and integration tests."""

from collections.abc import Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import hash_password
from app.main import create_app
from app.models import Base

TEST_ADMIN_EMAIL = "owner@example.com"
TEST_ADMIN_PASSWORD = "StrongTestPassword!123"


@pytest.fixture(scope="session")
def test_password_hash() -> str:
    """Compute an Argon2 password hash once per test session."""
    return hash_password(TEST_ADMIN_PASSWORD)


@pytest.fixture
def test_settings(test_password_hash: str, tmp_path) -> Settings:
    """Isolated Settings object for testing without reading local .env."""
    return Settings(
        app_env="test",
        app_secret_key="test-secret-key-with-at-least-thirty-two-characters",
        admin_email=TEST_ADMIN_EMAIL,
        admin_password_hash=test_password_hash,
        database_url="sqlite+pysqlite:///:memory:",
        mongodb_uri="",
        storage_backend="local",
        local_storage_path=str(tmp_path / "storage"),
        llm_provider="mock",
        serper_api_key="",
        serpapi_api_key="",
        jsearch_api_key="",
        adzuna_app_id="",
        adzuna_api_key="",
        groq_api_key="",
        gemini_api_key="",
        enable_remotive_source=False,
        enable_arbeitnow_source=False,
        enable_remoteok_source=False,
        enable_jobicy_source=False,
        enable_himalayas_source=False,
        enable_themuse_source=False,
        auth_rate_limit_attempts=5,
        auth_rate_limit_window_seconds=60,
    )


@pytest.fixture
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    """Provide an isolated in-memory SQLite session factory with schema created."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def client(
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient backed by isolated Settings and in-memory SQLite."""
    app = create_app(
        settings_override=test_settings,
        session_factory_override=db_session_factory,
    )
    with TestClient(app) as test_client:
        yield test_client
