from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings


def normalize_database_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs to use psycopg v3 driver with SQLAlchemy 2.

    Accepts Supabase Session Pooler connection strings such as:
    postgresql://postgres.<ref>:<pass>@aws-0-<region>.pooler.supabase.com:5432/postgres
    """
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def build_engine(database_url: str, *, serverless: bool = False) -> Engine:
    normalized = normalize_database_url(database_url)
    is_sqlite = normalized.lower().startswith("sqlite")

    if is_sqlite:
        eng = create_engine(normalized, connect_args={"check_same_thread": False})

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            """Enforce foreign-key constraints on every SQLite connection."""
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

        return eng

    # Serverless functions (Vercel): use NullPool so ephemeral instances do not leak or exhaust connections.
    if serverless:
        return create_engine(
            normalized,
            poolclass=NullPool,
            pool_pre_ping=True,
        )

    # Long-lived PostgreSQL / Supabase Session Pooler (port 5432)
    return create_engine(
        normalized,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=1800,
    )


settings = get_settings()
engine = build_engine(settings.DATABASE_URL, serverless=settings.is_production)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
