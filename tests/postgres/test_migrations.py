"""Migration cycles check both schema and PostgreSQL exclusion semantics."""

from datetime import UTC, datetime, timedelta

import asyncpg
import pytest

from tests.postgres.conftest import migrate, seed_database

pytestmark = [pytest.mark.postgres, pytest.mark.asyncio]


async def test_migrations_three_cycles(postgres_url: str) -> None:
    for _ in range(3):
        migrate(postgres_url, "upgrade", "head")
        async with asyncpg.create_pool(postgres_url, min_size=1, max_size=1) as pool:
            assert await pool.fetchval("SELECT version_num FROM alembic_version") == "0004"
            assert (
                await pool.fetchval("""
                SELECT count(*) FROM pg_constraint WHERE conname IN
                    ('assignments_driver_overlap', 'assignments_vehicle_overlap')
            """)
                == 2
            )
        migrate(postgres_url, "downgrade", "base")
        async with asyncpg.create_pool(postgres_url, min_size=1, max_size=1) as pool:
            assert await pool.fetchval("SELECT to_regclass('assignments')") is None
            assert await pool.fetchval("SELECT to_regclass('assignment_transitions')") is None
        migrate(postgres_url, "upgrade", "head")
        async with asyncpg.create_pool(postgres_url, min_size=1, max_size=1) as pool:
            assert await pool.fetchval("SELECT version_num FROM alembic_version") == "0004"
        migrate(postgres_url, "downgrade", "base")


async def test_expand_backfills_and_mirrors_legacy_releases(postgres_url: str) -> None:
    migrate(postgres_url, "upgrade", "0003")
    try:
        await seed_database(postgres_url)
        async with asyncpg.create_pool(postgres_url, min_size=1, max_size=1) as pool:
            await pool.execute("""
                INSERT INTO trips (id, order_id, status, planned_start, planned_end)
                SELECT id, id, 'assigned', pickup_at, planned_end
                FROM orders ORDER BY id LIMIT 1
            """)
            await pool.execute("""
                INSERT INTO assignments
                    (id, trip_id, driver_id, vehicle_id, planned_start, planned_end,
                     released_at, reason)
                SELECT id, id, '30000000-0000-4000-8000-000000000001',
                               '40000000-0000-4000-8000-000000000001',
                       planned_start, planned_end, now(), 'legacy'
                FROM trips
            """)
        migrate(postgres_url, "upgrade", "head")
        async with asyncpg.create_pool(postgres_url, min_size=1, max_size=1) as pool:
            assert await pool.fetchval("SELECT reason FROM assignment_transitions") == "legacy"
            await pool.execute("UPDATE assignments SET reason = 'updated'")
            assert await pool.fetchval("SELECT reason FROM assignment_transitions") == "updated"
        migrate(postgres_url, "downgrade", "0003")
        async with asyncpg.create_pool(postgres_url, min_size=1, max_size=1) as pool:
            assert await pool.fetchval("SELECT reason FROM assignments") == "updated"
    finally:
        migrate(postgres_url, "downgrade", "base")


@pytest.mark.parametrize(
    ("start_offset", "end_offset", "overlap"),
    [
        (-4, -2, False),
        (-3, 0, False),
        (2, 4, False),
        (3, 4, False),
        (-1, 1, True),
        (1, 3, True),
        (2 - 1 / 3600, 3, True),
        (0, 2, True),
        (0.5, 1, True),
    ],
)
@pytest.mark.parametrize("resource", ["driver", "vehicle"])
async def test_active_resource_exclusion(
    migrated_url: str, start_offset: float, end_offset: float, overlap: bool, resource: str
) -> None:
    baseline = datetime(2030, 1, 1, tzinfo=UTC)
    connection = await asyncpg.connect(migrated_url)
    transaction = connection.transaction()
    await transaction.start()
    try:
        await connection.execute(
            """
            INSERT INTO trips (id, order_id, status, planned_start, planned_end)
            SELECT id, id, 'assigned', $1::timestamptz, $1 + interval '2 hours'
            FROM orders WHERE id IN ('60000000-0000-4000-8000-000000000001',
                                     '60000000-0000-4000-8000-000000000002')
        """,
            baseline,
        )
        insert = """
            INSERT INTO assignments
                (id, trip_id, driver_id, vehicle_id, planned_start, planned_end)
            SELECT id, id, $2::text::uuid, $3::text::uuid, $4, $5
            FROM trips WHERE id = $1::text::uuid
        """
        await connection.execute(
            insert,
            "60000000-0000-4000-8000-000000000001",
            "30000000-0000-4000-8000-000000000001",
            "40000000-0000-4000-8000-000000000001",
            baseline,
            baseline + timedelta(hours=2),
        )
        args = (
            "60000000-0000-4000-8000-000000000002",
            "30000000-0000-4000-8000-000000000001"
            if resource == "driver"
            else "30000000-0000-4000-8000-000000000002",
            "40000000-0000-4000-8000-000000000001"
            if resource == "vehicle"
            else "40000000-0000-4000-8000-000000000002",
            baseline + timedelta(hours=start_offset),
            baseline + timedelta(hours=end_offset),
        )
        if overlap:
            with pytest.raises(
                asyncpg.ExclusionViolationError, match=f"assignments_{resource}_overlap"
            ):
                async with connection.transaction():
                    await connection.execute(insert, *args)
            await connection.execute("UPDATE assignments SET released_at = now()")
        assert await connection.execute(insert, *args) == "INSERT 0 1"
    finally:
        await transaction.rollback()
        await connection.close()
