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
PROJECT_ROOT = str(Path(__file__).resolve().parent.parent.parent)
for p in (BACKEND_DIR, PROJECT_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest
from httpx import ASGITransport, AsyncClient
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


@pytest.fixture
async def client(tmp_path):
    db_file = tmp_path / "test_diacare.sqlite"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        execution_options={"schema_translate_map": {settings.DB_SCHEMA: None}},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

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
