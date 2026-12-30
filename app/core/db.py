import logging
import ssl
from typing import AsyncGenerator

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from app.core.config import settings
from app.core.log_utils import describe_error

logger = logging.getLogger(__name__)

Base = declarative_base()


def _build_verified_ssl_context() -> ssl.SSLContext:
    """Create a strict TLS context with hostname & certificate verification enabled."""
    try:
        import certifi

        ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = True
    ssl_ctx.verify_mode = ssl.CERT_REQUIRED
    return ssl_ctx


def _create_engine_instance(target_url: str):
    connect_args = {}
    execution_options = {}
    is_sqlite = "sqlite" in target_url

    if is_sqlite:
        connect_args = {"check_same_thread": False}
        execution_options = {"schema_translate_map": {settings.DB_SCHEMA: None}}
        return create_async_engine(
            target_url,
            echo=False,
            future=True,
            connect_args=connect_args,
            execution_options=execution_options,
        )

    connect_args = {
        "command_timeout": 15,
        "timeout": 10,
    }
    if settings.REQUIRES_SSL:
        connect_args["ssl"] = _build_verified_ssl_context()

    return create_async_engine(
        target_url,
        echo=False,
        future=True,
        connect_args=connect_args,
        execution_options=execution_options,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_timeout=10,
    )


db_url = settings.DATABASE_URL_ASYNC
engine = _create_engine_instance(db_url)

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
            if "postgresql" in db_url:
                await session.execute(text(f'SET search_path TO "{settings.DB_SCHEMA}";'))
            yield session
        except HTTPException:
            # A normal refusal such as 404 or 401, not a database problem
            await session.rollback()
            raise
        except Exception as exc:
            logger.error("Database session error (%s)", describe_error(exc))
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Ensure schema and tables exist on startup (no silent split-brain fallback)."""
    async with engine.begin() as conn:
        if "postgresql" in db_url:
            logger.info("Ensuring PostgreSQL schema '%s' exists...", settings.DB_SCHEMA)
            await conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{settings.DB_SCHEMA}";'))
            await conn.execute(text(f'SET search_path TO "{settings.DB_SCHEMA}";'))
        await conn.run_sync(Base.metadata.create_all)
        backend_label = "PostgreSQL" if "postgresql" in db_url else "SQLite"
        logger.info("Database tables initialized successfully on %s.", backend_label)
