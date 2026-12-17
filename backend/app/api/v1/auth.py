"""Single-user authentication endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_app_settings, get_current_user_email
from app.core.config import Settings
from app.core.security import constant_time_equals, create_access_token, verify_password
from app.schemas.auth import LoginRequest, TokenResponse, UserProfileResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    """Extract client IP, respecting X-Forwarded-For when behind a proxy."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TokenResponse:
    """Authenticate the single configured owner and issue a JWT access token."""
    limiter = request.app.state.auth_rate_limiter
    if not limiter.allow(_client_ip(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please wait a minute before trying again.",
        )

    if not settings.admin_password_hash:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ADMIN_PASSWORD_HASH is not configured on the server.",
        )

    email_matches = constant_time_equals(payload.email.lower(), settings.admin_email.lower())
    password_matches = verify_password(payload.password, settings.admin_password_hash)

    if not (email_matches and password_matches):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token, expires_in = create_access_token(settings.admin_email, settings)
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=UserProfileResponse)
def read_current_user(
    email: Annotated[str, Depends(get_current_user_email)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> UserProfileResponse:
    """Return the authenticated candidate owner's session info and active safety caps."""
    return UserProfileResponse(
        email=email,
        app_env=settings.app_env,
        auto_apply_enabled=settings.auto_apply_enabled,
        daily_application_limit=settings.daily_application_limit,
        max_results_per_search=settings.max_results_per_search,
    )
