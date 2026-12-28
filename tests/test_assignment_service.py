"""Verify assignment behavior without HTTP, wall-clock time or a database."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from freight_platform.execution.adapters import AssignmentInputs
from freight_platform.execution.application import AssignTrip, travel_policy
from freight_platform.execution.domain import (
    AcceptedOrder,
    Assignment,
    AssignmentConflictError,
    TimeRange,
    Trip,
)

START = datetime(2030, 1, 1, tzinfo=UTC)
END = START + timedelta(hours=2)
TRIP_ID = UUID("a35b05f2-436f-47b6-9d51-2dbce93b4a09")
PAIR = Assignment("driver", "vehicle")


@pytest.fixture
def stand() -> tuple[AssignmentInputs, list[Trip]]:
    order = AcceptedOrder("carrier", START, END, "A", "B", frozenset({"vehicle"}))
    return AssignmentInputs(
        orders={"order": order}, drivers={"driver": "carrier"}, vehicles={"vehicle": "carrier"}
    ), []


def test_stores_and_publishes_the_trip_with_generated_id(
    stand: tuple[AssignmentInputs, list[Trip]],
) -> None:
    store, published = stand
    service = AssignTrip(
        store,
        lambda: START - timedelta(seconds=1),
        lambda: TRIP_ID,
        published.append,
        travel_policy(store.estimate),
    )

    trip = service.execute("order", PAIR)

    assert trip == store.trips["order"] == published[0]
    assert published == [trip]
    assert trip.trip_id == TRIP_ID
    assert trip.assignment == PAIR


def test_loading_boundary_rejects_without_storing_or_publishing(
    stand: tuple[AssignmentInputs, list[Trip]],
) -> None:
    store, published = stand
    service = AssignTrip(
        store, lambda: START, lambda: TRIP_ID, published.append, travel_policy(store.estimate)
    )

    with pytest.raises(AssignmentConflictError, match="Primary assignment is closed"):
        service.execute("order", PAIR)

    assert not store.trips
    assert not published


def test_touching_periods_do_not_overlap() -> None:
    assert not TimeRange(START, END).overlaps(TimeRange(END, END + timedelta(hours=1)))
