"""PostgreSQL adapter for the primary assignment transaction."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

import asyncpg
import structlog
from asyncpg.pool import PoolConnectionProxy

from freight_platform.execution.adapters import AssignmentInputs
from freight_platform.execution.application import AssignmentStore, AssignmentTransaction
from freight_platform.execution.domain import (
    AcceptedOrder,
    Assignment,
    AssignmentConflictError,
    AssignmentStorageUnavailableError,
    ResourceBusyError,
    TimeRange,
    Trip,
)

_LOCK_ORDER = """
    SELECT * FROM orders WHERE id = $1 AND status = 'accepted' FOR UPDATE
"""
_LOCK_DRIVER = "SELECT id FROM drivers WHERE id = $1 FOR UPDATE"
_LOCK_VEHICLE = "SELECT id FROM vehicles WHERE id = $1 FOR UPDATE"
_ASSIGNED = "SELECT EXISTS(SELECT FROM trips WHERE order_id = $1)"
_DRIVER_COMPANY = """
    SELECT d.carrier_id FROM drivers d
    JOIN accounts a ON a.id = d.account_id
    JOIN resource_states s ON s.driver_id = d.id
    WHERE d.id = $1 AND a.status = 'active' AND a.role = 'driver'
      AND a.carrier_id = d.carrier_id AND s.reconciled AND s.actual_trip_id IS NULL
    FOR SHARE OF a, s
"""
_VEHICLE_COMPANY = """
    SELECT v.carrier_id FROM vehicles v
    JOIN resource_states s ON s.vehicle_id = v.id
    JOIN orders o ON o.id = $2
    WHERE v.id = $1 AND v.available AND s.reconciled AND s.actual_trip_id IS NULL
      AND v.capacity_kg >= o.mass_kg
      AND v.length_m >= o.cargo_length_m
      AND v.width_m >= o.cargo_width_m
      AND v.height_m >= o.cargo_height_m
    FOR SHARE OF s
"""
_SCHEDULE = """
    SELECT t.id AS trip_id, t.order_id, a.driver_id, a.vehicle_id,
           a.planned_start, a.planned_end, o.carrier_id, o.pickup_address, o.delivery_address
    FROM assignments a
    JOIN trips t ON t.id = a.trip_id
    JOIN orders o ON o.id = t.order_id
    WHERE a.is_active AND (a.driver_id = $1 OR a.vehicle_id = $2)
"""
_SAVE_TRIP = """
    INSERT INTO trips (id, order_id, status, planned_start, planned_end)
    VALUES ($1, $2, 'assigned', $3, $4)
"""
_SAVE_ASSIGNMENT = """
    INSERT INTO assignments (id, trip_id, driver_id, vehicle_id, planned_start, planned_end)
    VALUES (gen_random_uuid(), $1, $2, $3, $4, $5)
"""
_CONFLICT_CONSTRAINTS = {
    "trips_order_id_key",
    "assignments_one_active_per_trip",
}
_OVERLAP_CONSTRAINTS = {
    "assignments_driver_overlap",
    "assignments_vehicle_overlap",
}


@dataclass
class AssignmentSnapshot(AssignmentInputs):
    existing_trip: bool = False

    def assigned(self, order_id: str) -> bool:
        return self.existing_trip or super().assigned(order_id)


def _uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


class PostgresAssignmentStore:
    def __init__(self, connection: asyncpg.Connection | PoolConnectionProxy) -> None:
        self.connection = connection

    async def load(self, order_id: str, pair: Assignment) -> AssignmentStore:
        snapshot = AssignmentSnapshot()
        order_key = _uuid(order_id)
        if order_key is None:
            return snapshot
        row = await self.connection.fetchrow(_LOCK_ORDER, order_key)
        if row is None:
            return snapshot

        driver_key = _uuid(pair.driver_id)
        vehicle_key = _uuid(pair.vehicle_id)
        driver_company = vehicle_company = None
        snapshot.existing_trip = bool(await self.connection.fetchval(_ASSIGNED, order_key))
        if not snapshot.existing_trip and driver_key is not None and vehicle_key is not None:
            # Keep order -> driver -> vehicle ordering across competing transactions.
            await self.connection.fetchval(_LOCK_DRIVER, driver_key)
            await self.connection.fetchval(_LOCK_VEHICLE, vehicle_key)
            driver_company = await self.connection.fetchval(_DRIVER_COMPANY, driver_key)
            vehicle_company = await self.connection.fetchval(
                _VEHICLE_COMPANY, vehicle_key, order_key
            )

        snapshot.orders[order_id] = AcceptedOrder(
            str(row["carrier_id"]),
            row["pickup_at"],
            row["planned_end"],
            row["pickup_address"],
            row["delivery_address"],
            frozenset({pair.vehicle_id}) if vehicle_company is not None else frozenset(),
        )
        if driver_company is None or vehicle_company is None:
            return snapshot

        snapshot.drivers[pair.driver_id] = str(driver_company)
        snapshot.vehicles[pair.vehicle_id] = str(vehicle_company)
        for existing in await self.connection.fetch(_SCHEDULE, driver_key, vehicle_key):
            existing_id = str(existing["order_id"])
            driver = existing["driver_id"]
            vehicle = existing["vehicle_id"]
            start, end = existing["planned_start"], existing["planned_end"]
            snapshot.orders[existing_id] = AcceptedOrder(
                str(existing["carrier_id"]),
                start,
                end,
                existing["pickup_address"],
                existing["delivery_address"],
                frozenset(),
            )
            snapshot.trips[existing_id] = Trip(
                existing["trip_id"],
                existing_id,
                Assignment(
                    pair.driver_id if driver == driver_key else str(driver),
                    pair.vehicle_id if vehicle == vehicle_key else str(vehicle),
                ),
                TimeRange(start, end),
            )
        return snapshot

    async def save(self, trip: Trip) -> None:
        start, end = trip.period.starts_at, trip.period.ends_at
        await self.connection.execute(_SAVE_TRIP, trip.trip_id, UUID(trip.order_id), start, end)
        await self.connection.execute(
            _SAVE_ASSIGNMENT,
            trip.trip_id,
            UUID(trip.assignment.driver_id),
            UUID(trip.assignment.vehicle_id),
            start,
            end,
        )


@asynccontextmanager
async def assignment_transaction(
    pool: asyncpg.Pool,
) -> AsyncIterator[AssignmentTransaction]:
    try:
        async with pool.acquire(timeout=5) as connection, connection.transaction():
            yield PostgresAssignmentStore(connection)
    except asyncpg.IntegrityConstraintViolationError as error:
        if error.constraint_name in _OVERLAP_CONSTRAINTS:
            raise ResourceBusyError("A resource is already assigned in this interval") from None
        if error.constraint_name in _CONFLICT_CONSTRAINTS:
            raise AssignmentConflictError("The order is already assigned") from None
        structlog.get_logger().error("assignment_integrity_error", sqlstate=error.sqlstate)
        raise AssignmentStorageUnavailableError("Assignment storage is unavailable") from None
    except (asyncpg.PostgresError, OSError, TimeoutError) as error:
        structlog.get_logger().error("assignment_storage_error", error_type=type(error).__name__)
        raise AssignmentStorageUnavailableError("Assignment storage is unavailable") from None
