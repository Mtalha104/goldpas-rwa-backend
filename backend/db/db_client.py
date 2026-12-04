"""Async SQLAlchemy engine and session factory."""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from backend.config.settings import get_settings


class Base(DeclarativeBase):
    """Declarative base for all SQLAlchemy ORM models."""


settings = get_settings()

def _engine_kwargs() -> dict:
    """Serverless hosts (Vercel) spin up many short-lived instances: don't keep a pool open,
    and disable asyncpg prepared statements when going through PgBouncer (Supabase pooler)."""
    kwargs: dict = {"echo": settings.DEBUG, "future": True, "pool_pre_ping": True}
    if settings.SERVERLESS:
        from sqlalchemy.pool import NullPool

        kwargs["poolclass"] = NullPool
    if settings.DB_PGBOUNCER:
        kwargs["connect_args"] = {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
    return kwargs


engine: AsyncEngine = create_async_engine(settings.DATABASE_URL, **_engine_kwargs())

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    from backend.db.chain_tracking import record_orphans, sent_in_this_request, start_tracking, stop_tracking

    token = start_tracking()
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception as exc:
            await session.rollback()
            # Chain writes that succeeded before the DB failed must not vanish silently
            await record_orphans(sent_in_this_request(), exc)
            raise
        finally:
            await session.close()
            stop_tracking(token)
