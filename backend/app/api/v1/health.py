"""Liveness and database readiness endpoints."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_db_session
from app.core.config import Settings
from app.core.database import check_database_health
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_liveness(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> HealthResponse:
    """Lightweight liveness check used by Docker, Render, and the frontend."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


@router.get("/health/ready", response_model=ReadinessResponse)
def health_readiness(
    response: Response,
    db: Annotated[Session, Depends(get_db_session)],
) -> ReadinessResponse:
    """Verify PostgreSQL connectivity before marking the service ready."""
    db_ok = check_database_health(db)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if db_ok else "degraded",
        database="connected" if db_ok else "unreachable",
        timestamp=datetime.now(UTC),
    )
