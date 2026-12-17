"""Password hashing, JWT helpers, and sliding-window rate limiting."""

from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
import hmac
import threading
import time
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import Settings

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if len(plain_password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def constant_time_equals(a: str, b: str) -> bool:
    """Compare two strings in constant time."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def create_access_token(subject: str, settings: Settings) -> tuple[str, int]:
    """Create a signed HS256 JWT token and return (token, ttl_seconds)."""
    ttl_seconds = settings.access_token_expire_minutes * 60
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
        "type": "access",
    }
    token = jwt.encode(payload, settings.app_secret_key, algorithm="HS256")
    return token, ttl_seconds


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Decode and validate an access JWT token, raising ValueError on failure."""
    try:
        payload = jwt.decode(token, settings.app_secret_key, algorithms=["HS256"])
    except InvalidTokenError as exc:
        raise ValueError("Invalid or expired authentication token.") from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise ValueError("Invalid token claims.")
    return payload


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client IP."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Record an attempt for key and return True if within rate limit."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_attempts:
                return False
            bucket.append(now)
            return True

    def reset(self) -> None:
        """Clear all recorded attempts (useful for test isolation)."""
        with self._lock:
            self._hits.clear()
