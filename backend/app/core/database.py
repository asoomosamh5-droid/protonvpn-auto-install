from typing import AsyncGenerator
from urllib.parse import urlsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import AsyncAdaptedQueuePool

from app.core.config import settings


def _asyncpg_connect_args(url: str) -> dict:
    """Free-tier / external-Postgres connection tweaks for asyncpg.

    - Neon hosts require TLS: ``ssl=True``.
    - PgBouncer in transaction mode (Neon's ``-pooler`` endpoint)
      cannot prepare statements server-side across clients, so the
      asyncpg prepared-statement cache is disabled there — otherwise
      intermittent "prepared statement does not exist" errors appear.
    Render-internal and local hosts need neither.
    """
    host = (urlsplit(url).hostname or "").lower()
    args: dict = {}
    if "neon.tech" in host:
        args["ssl"] = True
    if "-pooler" in host or "pgbouncer" in host:
        args["statement_cache_size"] = 0
    return args

# AsyncAdaptedQueuePool (was NullPool): the backend is a long-lived
# process, so connections are pooled and reused instead of paying a
# fresh connect/handshake per session. pool_pre_ping protects against
# stale sockets after idle/recycle periods; sizes are env-tunable.
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    future=True,
    poolclass=AsyncAdaptedQueuePool,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_recycle=settings.db_pool_recycle,
    pool_timeout=settings.db_pool_timeout,
    pool_pre_ping=True,
    connect_args=_asyncpg_connect_args(settings.database_url),
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def check_db_connection() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
            return True
    except Exception:
        return False
