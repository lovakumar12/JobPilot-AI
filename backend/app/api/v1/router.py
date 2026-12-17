"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1 import applications, auth, candidate, health, matching, search, security, settings

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(candidate.router)
api_router.include_router(search.router)
api_router.include_router(matching.router)
api_router.include_router(applications.router)
api_router.include_router(settings.router)
api_router.include_router(security.router)
