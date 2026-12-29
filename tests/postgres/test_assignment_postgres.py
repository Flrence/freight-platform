"""Exercise the actual HTTP composition on PostgreSQL."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import asyncpg
import pytest
from fastapi.testclient import TestClient
from pydantic import PostgresDsn

from freight_platform.app import create_app
from freight_platform.config import Settings

pytestmark = pytest.mark.postgres
PAIR = {
    "driver_id": "30000000-0000-4000-8000-000000000001",
    "vehicle_id": "40000000-0000-4000-8000-000000000001",
}


def endpoint(order: int) -> str:
    return f"/v1/orders/60000000-0000-4000-8000-{order:012d}/assignments"


async def release_in_journal(url: str, order: int) -> None:
    connection = await asyncpg.connect(url)
    try:
        order_id = UUID(f"60000000-0000-4000-8000-{order:012d}")
        assert (
            await connection.execute(
                """
                INSERT INTO assignment_transitions (assignment_id, released_at, reason)
                SELECT a.id, now(), 'test release'
                FROM assignments a JOIN trips t ON t.id = a.trip_id WHERE t.order_id = $1
        """,
                order_id,
            )
            == "INSERT 0 1"
        )
        assert (
            await connection.fetchval(
                """
            SELECT r.reason FROM assignment_transitions r
            JOIN assignments a ON a.id = r.assignment_id
                JOIN trips t ON t.id = a.trip_id WHERE t.order_id = $1 AND NOT a.is_active
        """,
                order_id,
            )
            == "test release"
        )
    finally:
        await connection.close()


def test_competing_requests_and_persistence_across_api_restart(migrated_url: str) -> None:
    settings = Settings(database_url=PostgresDsn(migrated_url), environment="test")
    start = Barrier(2)
    with TestClient(create_app(settings)) as client, ThreadPoolExecutor(2) as workers:

        def assign(order: int) -> tuple[int, int]:
            start.wait(timeout=10)
            return order, client.post(endpoint(order), json=PAIR).status_code

        results = dict(workers.map(assign, (1, 2)))
        assert sorted(results.values()) == [201, 409]
        winner = next(order for order, status in results.items() if status == 201)
        loser = next(order for order, status in results.items() if status == 409)
        assert client.post(endpoint(3), json=PAIR).status_code == 201

    with TestClient(create_app(settings)) as client:
        assert client.post(endpoint(winner), json=PAIR).status_code == 409
        foreign_vehicle = {**PAIR, "vehicle_id": "40000000-0000-4000-8000-000000000003"}
        assert client.post(endpoint(4), json=foreign_vehicle).status_code == 422
        asyncio.run(release_in_journal(migrated_url, winner))
        assert client.post(endpoint(loser), json=PAIR).status_code == 201


def test_database_unavailable_is_a_safe_error(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
        response = client.post(endpoint(1), json=PAIR)
        assert response.status_code == 503
        assert response.json() == {
            "type": "urn:freight:problem:unavailable",
            "title": "Service unavailable",
            "status": 503,
            "request_id": response.headers["X-Request-ID"],
        }
