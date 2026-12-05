# ---------------------------------------------------------------------------
# Database setup
# ---------------------------------------------------------------------------
# This module creates the async SQLAlchemy engine and session factory,
# and provides the session dependency used by FastAPI.
# ---------------------------------------------------------------------------

# Standard library imports
from collections.abc import AsyncGenerator
import os

# SQLAlchemy async support
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
# NullPool disables connection pooling
from sqlalchemy.pool import NullPool

# Application settings (database URL, debug flag, etc.)
from ..core.config import settings


# ---------------------------------------------------------------------------
# Engine configuration
# ---------------------------------------------------------------------------

# "echo" logs every SQL statement when debug mode is enabled.
engine_kwargs: dict = {"echo": settings.debug}

# Setting TRACERCA_DB_NULL_POOL=true opens a new connection each time
# instead of reusing pooled ones.
if os.environ.get("TRACERCA_DB_NULL_POOL", "").lower() == "true":
    engine_kwargs["poolclass"] = NullPool

# One engine is created when this module is imported and then shared.
engine = create_async_engine(
    settings.database_url,
    **engine_kwargs,
)

# ---------------------------------------------------------------------------
# Session factory
# ---------------------------------------------------------------------------

# Each call to AsyncSessionLocal() returns a new session.
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    # Keep loaded objects usable after commit without reloading them.
    expire_on_commit=False,
)


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Provide a database session for FastAPI dependencies."""

    # The context manager closes the session automatically.
    async with AsyncSessionLocal() as session:
        # Hand the session to the caller; cleanup runs afterwards.
        yield session
