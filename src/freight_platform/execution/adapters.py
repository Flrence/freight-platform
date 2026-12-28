"""Local adapters; persistent storage and external routing belong to later modules."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import timedelta

import structlog

from freight_platform.execution.domain import AcceptedOrder, Assignment, Trip


@dataclass
class AssignmentInputs:
    orders: dict[str, AcceptedOrder] = field(default_factory=dict)
    drivers: dict[str, str] = field(default_factory=dict)
    vehicles: dict[str, str] = field(default_factory=dict)
    travel_times: dict[tuple[str, str], timedelta] = field(default_factory=dict)
    trips: dict[str, Trip] = field(default_factory=dict)

    def order(self, order_id: str) -> AcceptedOrder | None:
        return self.orders.get(order_id)

    def assigned(self, order_id: str) -> bool:
        return order_id in self.trips

    def eligible(self, order: AcceptedOrder, pair: Assignment) -> bool:
        return (
            self.drivers.get(pair.driver_id) == order.company_id
            and self.vehicles.get(pair.vehicle_id) == order.company_id
            and pair.vehicle_id in order.compatible_vehicles
        )

    def schedule(self) -> Iterator[tuple[Trip, AcceptedOrder]]:
        for trip in self.trips.values():
            yield trip, self.orders[trip.order_id]

    def add(self, trip: Trip) -> None:
        self.trips[trip.order_id] = trip

    def estimate(self, source: str, target: str) -> timedelta | None:
        return self.travel_times.get((source, target))


def log_assignment(trip: Trip) -> None:
    structlog.get_logger().info("trip_assigned")
