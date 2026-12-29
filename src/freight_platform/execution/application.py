"""Execute a primary assignment using explicit dependencies."""

from collections.abc import Callable, Iterable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from freight_platform.execution.domain import (
    AcceptedOrder,
    Assignment,
    AssignmentConflictError,
    InvalidAssignmentError,
    OrderNotFoundError,
    ResourceBusyError,
    TimeRange,
    TravelTimeUnavailableError,
    Trip,
)


class AssignmentStore(Protocol):
    def order(self, order_id: str) -> AcceptedOrder | None: ...
    def assigned(self, order_id: str) -> bool: ...
    def eligible(self, order: AcceptedOrder, pair: Assignment) -> bool: ...
    def schedule(self) -> Iterable[tuple[Trip, AcceptedOrder]]: ...
    def add(self, trip: Trip) -> None: ...


TravelPolicy = Callable[[str, str, timedelta], None]


class AssignmentCommand(Protocol):
    async def assign(self, order_id: str, pair: Assignment) -> Trip: ...


@dataclass
class AssignTrip:
    store: AssignmentStore
    now: Callable[[], datetime]
    new_id: Callable[[], UUID]
    publish: Callable[[Trip], None]
    check_travel: TravelPolicy

    def execute(self, order_id: str, pair: Assignment) -> Trip:
        order = self.store.order(order_id)
        if order is None:
            raise OrderNotFoundError("Accepted order not found")
        period = TimeRange(order.starts_at, order.ends_at)
        if self.now() >= period.starts_at or self.store.assigned(order_id):
            raise AssignmentConflictError("Primary assignment is closed")
        if not self.store.eligible(order, pair):
            raise InvalidAssignmentError("Resources are not eligible")

        for existing, existing_order in self.store.schedule():
            if not existing.assignment.shares_resource(pair):
                continue
            if period.overlaps(existing.period):
                raise ResourceBusyError("A resource is already assigned in this interval")
            if existing.period.ends_at <= period.starts_at:
                self.check_travel(
                    existing_order.dropoff, order.pickup, period.starts_at - existing.period.ends_at
                )
            else:
                self.check_travel(
                    order.dropoff, existing_order.pickup, existing.period.starts_at - period.ends_at
                )

        trip = Trip(self.new_id(), order_id, pair, period)
        self.store.add(trip)
        self.publish(trip)
        return trip

    async def assign(self, order_id: str, pair: Assignment) -> Trip:
        return self.execute(order_id, pair)


class AssignmentTransaction(Protocol):
    async def load(self, order_id: str, pair: Assignment) -> AssignmentStore: ...
    async def save(self, trip: Trip) -> None: ...


@dataclass
class PersistAssignment:
    transaction: Callable[[], AbstractAsyncContextManager[AssignmentTransaction]]
    now: Callable[[], datetime]
    new_id: Callable[[], UUID]
    publish: Callable[[Trip], None]
    check_travel: TravelPolicy

    async def assign(self, order_id: str, pair: Assignment) -> Trip:
        staged: list[Trip] = []
        async with self.transaction() as transaction:
            snapshot = await transaction.load(order_id, pair)
            trip = AssignTrip(
                snapshot, self.now, self.new_id, staged.append, self.check_travel
            ).execute(order_id, pair)
            await transaction.save(trip)
        for event in staged:
            self.publish(event)
        return trip


def travel_policy(estimate: Callable[[str, str], timedelta | None]) -> TravelPolicy:
    """Use a zero-move strategy at one address and an estimate otherwise."""

    def no_relocation(source: str, target: str, gap: timedelta) -> None:
        return None

    def relocation(source: str, target: str, gap: timedelta) -> None:
        duration = estimate(source, target)
        if duration is None:
            raise TravelTimeUnavailableError("Travel time is unavailable")
        if gap < duration:
            raise AssignmentConflictError("A resource cannot reach the next pickup in time")

    def check(source: str, target: str, gap: timedelta) -> None:
        strategy = no_relocation if source == target else relocation
        strategy(source, target, gap)

    return check
