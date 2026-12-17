"""Pydantic schemas for liveness and readiness health endpoints."""

from datetime import datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Service liveness payload."""

    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Database and dependency readiness payload."""

    status: str
    database: str
    timestamp: datetime
