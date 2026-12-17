"""Unit tests for password hashing, JWT tokens, and production config guards."""

import pytest

from app.core.config import Settings
from app.core.security import (
    SlidingWindowRateLimiter,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_and_verify() -> None:
    hashed = hash_password("MySecurePass123")
    assert hashed.startswith("$argon2")
    assert verify_password("MySecurePass123", hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("MySecurePass123", "not-a-valid-hash") is False


def test_short_password_rejected() -> None:
    with pytest.raises(ValueError, match="at least 8 characters"):
        hash_password("short")


def test_jwt_roundtrip_and_invalid_secret(test_settings: Settings) -> None:
    token, ttl = create_access_token("owner@example.com", test_settings)
    assert ttl == test_settings.access_token_expire_minutes * 60

    claims = decode_access_token(token, test_settings)
    assert claims["sub"] == "owner@example.com"
    assert claims["type"] == "access"

    other_settings = test_settings.model_copy(
        update={"app_secret_key": "different-secret-key-at-least-32-chars-long"}
    )
    with pytest.raises(ValueError, match="Invalid or expired"):
        decode_access_token(token, other_settings)


def test_production_mode_rejects_default_secrets() -> None:
    with pytest.raises(ValueError, match="APP_SECRET_KEY"):
        Settings(
            app_env="production",
            app_secret_key="dev-only-secret-key-change-before-production-32chars",
            admin_password_hash="$argon2id$v=19$m=65536,t=3,p=4$dummy$dummy",
        )

    with pytest.raises(ValueError, match="ADMIN_PASSWORD_HASH"):
        Settings(
            app_env="production",
            app_secret_key="a-real-production-secret-key-over-32-characters",
            admin_password_hash="",
        )


def test_rate_limiter_enforces_window() -> None:
    limiter = SlidingWindowRateLimiter(max_attempts=2, window_seconds=60)
    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is False
    assert limiter.allow("5.6.7.8") is True
    limiter.reset()
    assert limiter.allow("1.2.3.4") is True
