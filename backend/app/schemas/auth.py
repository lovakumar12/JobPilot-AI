"""Pydantic schemas for single-user authentication."""

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """Credentials payload for single-user login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserProfileResponse(BaseModel):
    """Authenticated owner profile summary."""

    email: EmailStr
    role: str = "owner"
    app_env: str
    auto_apply_enabled: bool
    daily_application_limit: int
    max_results_per_search: int
