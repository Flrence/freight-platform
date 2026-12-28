"""One disposable PostgreSQL instance; separate databases for schema and HTTP tests."""

import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import asyncpg
import pytest
from testcontainers.postgres import PostgresContainer

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer("postgres:17-alpine", driver=None) as postgres:
        yield postgres.get_connection_url()


def migrate(url: str, action: str, target: str) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), action, target],
        env={**os.environ, "DATABASE_URL": url},
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


async def seed_database(postgres_url: str) -> None:
    connection = await asyncpg.connect(postgres_url)
    try:
        seed = (ROOT / "seeds/01_assignment_demo.sql").read_text(encoding="utf-8")
        await connection.execute(seed)
        await connection.execute(seed)
    finally:
        await connection.close()


@pytest.fixture(scope="module")
def migrated_url(postgres_url: str) -> Iterator[str]:
    migrate(postgres_url, "upgrade", "head")
    try:
        asyncio.run(seed_database(postgres_url))
        yield postgres_url
    finally:
        migrate(postgres_url, "downgrade", "base")
