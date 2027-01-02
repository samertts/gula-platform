from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import database


def test_niam_async_url_normalizes_sqlite_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NIAM_DATABASE_URL", "sqlite:///./gula.db")

    url = database._build_niam_async_url()

    assert url.drivername == "sqlite+aiosqlite"
    assert url.database == "./gula.db"


def test_niam_async_url_normalizes_postgres_to_asyncpg(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "NIAM_DATABASE_URL",
        "postgresql://gula_user:secret@localhost:5432/gula",
    )

    url = database._build_niam_async_url()

    assert url.drivername == "postgresql+asyncpg"
    assert url.username == "gula_user"
    assert url.password == "secret"
    assert url.host == "localhost"
    assert url.database == "gula"


def test_niam_async_url_rejects_unreviewed_drivers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NIAM_DATABASE_URL", "mysql://user:secret@localhost/gula")

    with pytest.raises(RuntimeError, match=r"supports PostgreSQL.*and SQLite"):
        database._build_niam_async_url()


@pytest.mark.asyncio
async def test_get_niam_db_yields_a_working_async_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NIAM_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    await database.dispose_niam_database()

    dependency = database.get_niam_db()
    session = await anext(dependency)
    try:
        assert isinstance(session, AsyncSession)
        result = await session.execute(text("SELECT 1"))
        assert result.scalar_one() == 1
    finally:
        await dependency.aclose()
        await database.dispose_niam_database()
