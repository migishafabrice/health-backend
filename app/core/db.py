import logging
from typing import AsyncGenerator
from sqlalchemy import text, event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from app.core.config import settings

logger = logging.getLogger(__name__)

Base = declarative_base()

# Configure engine depending on database engine
connect_args = {}
if "sqlite" in settings.DATABASE_URL_ASYNC:
    connect_args = {"check_same_thread": False}
elif settings.REQUIRES_SSL:
    # Neon / SSL-enabled PostgreSQL connections require asyncpg SSL config
    try:
        import ssl as _ssl
        ssl_ctx = _ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = _ssl.CERT_NONE
        connect_args = {"ssl": ssl_ctx}
    except Exception as e:
        logger.warning(f"Could not create SSL context for asyncpg: {e}")
        connect_args = {"ssl": "require"}

engine = create_async_engine(
    settings.DATABASE_URL_ASYNC,
    echo=False,
    future=True,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_recycle=300,
)


@event.listens_for(engine.sync_engine, "connect")
def _set_search_path(dbapi_connection, connection_record):
    """Set schema search_path on every new raw connection (both sync/async via sync_engine)."""
    if "postgresql" in settings.DATABASE_URL_ASYNC:
        cursor = dbapi_connection.cursor()
        cursor.execute(f"SET search_path TO {settings.DB_SCHEMA}, public;")
        cursor.close()


async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        try:
            if "postgresql" in settings.DATABASE_URL_ASYNC:
                await session.execute(text(f"SET search_path TO {settings.DB_SCHEMA}, public;"))
            yield session
        finally:
            await session.close()


async def init_db() -> None:
    """Ensure schema and tables exist on startup."""
    async with engine.begin() as conn:
        if "postgresql" in settings.DATABASE_URL_ASYNC:
            logger.info(f"Ensuring PostgreSQL schema '{settings.DB_SCHEMA}' exists...")
            await conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {settings.DB_SCHEMA};"))
            await conn.execute(text(f"SET search_path TO {settings.DB_SCHEMA}, public;"))
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables initialized successfully.")
