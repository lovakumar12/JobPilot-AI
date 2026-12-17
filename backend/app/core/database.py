"""SQLAlchemy engine and database session management."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine tuned for PostgreSQL or SQLite test runs."""
    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a configured SQLAlchemy session factory."""
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_session_dependency(session_factory: sessionmaker[Session]):
    """Build a FastAPI generator dependency yielding a scoped DB session."""

    def _get_db() -> Generator[Session, None, None]:
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    return _get_db


def check_database_health(db: Session) -> bool:
    """Return True when the database responds to a lightweight SELECT 1 probe."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def create_default_engine_and_factory(settings: Settings) -> tuple[Engine, sessionmaker[Session]]:
    """Convenience builder used by app startup."""
    engine = build_engine(settings.database_url)
    return engine, build_session_factory(engine)
