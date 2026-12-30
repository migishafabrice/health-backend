import os
import sys
from pathlib import Path

# Set test environment BEFORE importing app modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DB_HOST"] = "sqlite"
os.environ["DB_CONNECTION_STRING"] = ""
os.environ["SECRET_KEY"] = "test_only_secret_key_minimum_32_characters_long_0001"
os.environ["RATE_LIMIT_ENABLED"] = "false"

BACKEND_DIR = str(Path(__file__).resolve().parent.parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_db
from app.core.config import settings
from app.core.db import Base
from app.core.rate_limit import reset_rate_limits
from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _reset_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()


def _create_test_engine(tmp_path):
    """SQLite by default, or the Postgres database in TEST_DATABASE_URL."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        return create_async_engine(
            f"sqlite+aiosqlite:///{tmp_path / 'test_diacare.sqlite'}",
            connect_args={"check_same_thread": False},
            execution_options={"schema_translate_map": {settings.DB_SCHEMA: None}},
        )
    # Every test empties all tables, so never accept a database that may be real
    if "test" not in (make_url(url).database or ""):
        raise RuntimeError("The database in TEST_DATABASE_URL must have 'test' in its name.")
    return create_async_engine(
        url, connect_args={"server_settings": {"search_path": settings.DB_SCHEMA}}
    )


@pytest.fixture
async def client(tmp_path):
    engine = _create_test_engine(tmp_path)
    async with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            await conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{settings.DB_SCHEMA}"'))
        await conn.run_sync(Base.metadata.create_all)
        if engine.dialect.name == "postgresql":
            tables = ", ".join(str(table) for table in Base.metadata.sorted_tables)
            await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def _override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    await engine.dispose()
