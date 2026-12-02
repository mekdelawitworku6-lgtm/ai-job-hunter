"""Shared pytest fixtures for isolated async API and database testing."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.database.models
from app.core.config import settings
from app.core.security import login_rate_limiter
from app.database.session import Base, get_db
from app.main import app


@pytest.fixture
async def session_factory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    """Provide an isolated SQLite async_sessionmaker and temporary CV storage."""
    db_file = tmp_path / "test.db"
    cv_dir = tmp_path / "cv_storage"
    cv_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "cv_storage_dir", str(cv_dir))
    login_rate_limiter._attempts.clear()

    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncClient, None]:
    """Yield an AsyncClient wired to the isolated test session_factory."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.clear()
