"""FastAPI application factory for JobPilot AI."""

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.database import create_default_engine_and_factory
from app.core.logging import configure_logging
from app.core.security import SlidingWindowRateLimiter


def create_app(
    settings_override: Settings | None = None,
    session_factory_override: sessionmaker[Session] | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = settings_override or get_settings()
    configure_logging()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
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
