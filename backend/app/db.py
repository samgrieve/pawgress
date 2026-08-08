"""Engine, session factory and the household-settings accessor."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_config
from .models import Base, HouseholdSettings

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _configure_sqlite(dbapi_connection, _record) -> None:
    """Pragmas that matter for a small always-on app.

    WAL lets the scheduler write while a kiosk reads; foreign_keys is off by
    default in SQLite and we rely on cascades; busy_timeout turns the rare
    write collision into a short wait instead of an error.
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        config = get_config()
        url = config.resolved_database_url
        if url.startswith("sqlite") and ":memory:" not in url:
            config.data_dir.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(url, future=True, pool_pre_ping=True)
        if _engine.dialect.name == "sqlite":
            event.listen(_engine, "connect", _configure_sqlite)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _SessionLocal


def reset_engine() -> None:
    """Drop cached engine/session state. Used by tests between databases."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_db() -> Iterator[Session]:
    """FastAPI dependency."""
    with get_session_factory()() as session:
        yield session


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional scope for background jobs and CLI commands."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_settings(session: Session) -> HouseholdSettings:
    """Fetch the single settings row, creating it on first access."""
    settings = session.scalar(select(HouseholdSettings).where(HouseholdSettings.id == 1))
    if settings is None:
        settings = HouseholdSettings(id=1)
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def create_all() -> None:
    """Create tables directly. Used by tests; production goes via Alembic.

    The suggested health tags are seeded here as well as in the migration that
    introduced them, so a schema built this way matches a migrated one. Both
    read the same constant, so they cannot drift apart.
    """
    from .services.health import ensure_suggested_tags

    Base.metadata.create_all(get_engine())
    with get_session_factory()() as session:
        ensure_suggested_tags(session)


def data_path(*parts: str) -> Path:
    return get_config().data_dir.joinpath(*parts)
