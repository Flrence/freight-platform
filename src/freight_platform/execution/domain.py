"""Models and rules for primary trip assignments."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


class AssignmentError(Exception):
    """A primary assignment was rejected."""


class OrderNotFoundError(AssignmentError):
    """The order is not available for assignment."""


class InvalidAssignmentError(AssignmentError):
    """The interval or selected resource pair is invalid."""


class AssignmentConflictError(AssignmentError):
    """The order or a selected resource is no longer available."""


class ResourceBusyError(AssignmentConflictError):
    """A selected resource is assigned to an overlapping trip."""


class TravelTimeUnavailableError(AssignmentError):
    """Resource availability cannot be confirmed without travel time."""


class AssignmentStorageUnavailableError(AssignmentError):
    """The assignment transaction could not be completed."""


@dataclass(frozen=True)
class TimeRange:
    starts_at: datetime
    ends_at: datetime

    def __post_init__(self) -> None:
        if self.ends_at <= self.starts_at:
            raise InvalidAssignmentError("Invalid planned interval")

    def overlaps(self, other: "TimeRange") -> bool:
        return self.starts_at < other.ends_at and other.starts_at < self.ends_at


@dataclass(frozen=True)
class Assignment:
    driver_id: str
    vehicle_id: str

    def shares_resource(self, other: "Assignment") -> bool:
        return self.driver_id == other.driver_id or self.vehicle_id == other.vehicle_id


@dataclass(frozen=True)
class AcceptedOrder:
    company_id: str
    starts_at: datetime
    ends_at: datetime
    pickup: str
    dropoff: str
    compatible_vehicles: frozenset[str]


@dataclass(frozen=True)
class Trip:
    trip_id: UUID
    order_id: str
    assignment: Assignment
    period: TimeRange
