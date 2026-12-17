"""FastAPI application factory for JobPilot AI."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.database import create_default_engine_and_factory
from app.core.logging import configure_logging
from app.core.security import SlidingWindowRateLimiter
from app.models.candidate import CandidateProfile
from app.services.storage import restore_snapshot_from_mongo

logger = logging.getLogger(__name__)


def create_app(
    settings_override: Settings | None = None,
    session_factory_override: sessionmaker[Session] | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = settings_override or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.app_env != "test" and settings.mongodb_uri:
            try:
                with session_factory() as db:
                    if db.scalar(select(CandidateProfile).limit(1)) is None:
                        restore_snapshot_from_mongo(db, settings)
            except Exception as exc:
                logger.warning("Startup MongoDB restore check skipped: %s", exc)
        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    if session_factory_override is not None:
        session_factory = session_factory_override
    else:
        engine, session_factory = create_default_engine_and_factory(settings)
        app.state.engine = engine

    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.auth_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=settings.auth_rate_limit_attempts,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    app.include_router(api_router)
    return app


app = create_app()
