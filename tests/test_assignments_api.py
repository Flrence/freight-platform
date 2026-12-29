"""Observed behavior of the primary assignment route before refactoring."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from freight_platform.api.assignments import AcceptedOrder, AssignmentInputs
from freight_platform.app import create_app
from freight_platform.config import Settings

PAIR = {"driver_id": "d1", "vehicle_id": "v1"}


@pytest.fixture
def stand(settings: Settings) -> tuple[TestClient, AssignmentInputs]:
    app = create_app(settings)
    starts = datetime.now(UTC) + timedelta(days=1)
    order = AcceptedOrder(
        "carrier", starts, starts + timedelta(hours=2), "A", "B", frozenset({"v1", "v2"})
    )
    inputs = AssignmentInputs(
        orders={"first": order, "second": order},
        drivers={"d1": "carrier", "d2": "carrier", "foreign": "another-carrier"},
        vehicles={"v1": "carrier", "v2": "carrier"},
    )
    app.state.assignment_inputs = inputs
    return TestClient(app), inputs


def test_assigns_both_resources_for_an_accepted_order(
    stand: tuple[TestClient, AssignmentInputs],
) -> None:
    client, inputs = stand
    result = client.post("/v1/orders/first/assignments", json=PAIR)

    assert result.status_code == 201
    body = result.json()
    assert body["order_id"] == "first"
    assert body["driver_id"] == "d1" and body["vehicle_id"] == "v1"
    assert UUID(body["trip_id"]).version == 4
    assert inputs.trips["first"].trip_id == UUID(body["trip_id"])


@pytest.mark.parametrize(
    "pair",
    [PAIR, {"driver_id": "d1", "vehicle_id": "v2"}, {"driver_id": "d2", "vehicle_id": "v1"}],
    ids=["both-busy", "driver-busy", "vehicle-busy"],
)
def test_rejects_resource_overlap(
    stand: tuple[TestClient, AssignmentInputs], pair: dict[str, str]
) -> None:
    client, inputs = stand
    first = inputs.orders["first"]
    inputs.orders["second"] = replace(first, starts_at=first.ends_at - timedelta(seconds=1))
    assert client.post("/v1/orders/first/assignments", json=PAIR).status_code == 201

    response = client.post("/v1/orders/second/assignments", json=pair)
    assert response.status_code == 409
    assert response.json()["type"] == "urn:freight:problem:resource-busy"
    assert "second" not in inputs.trips


@pytest.mark.parametrize(
    ("pickup", "estimate", "status"),
    [("B", None, 201), ("C", None, 503), ("C", timedelta(minutes=1), 409)],
    ids=["touching", "unknown-travel-time", "not-enough-time"],
)
def test_checks_relocation_between_adjacent_trips(
    stand: tuple[TestClient, AssignmentInputs], pickup: str, estimate: timedelta | None, status: int
) -> None:
    client, inputs = stand
    first = inputs.orders["first"]
    inputs.orders["second"] = replace(
        first, starts_at=first.ends_at, ends_at=first.ends_at + timedelta(hours=2), pickup=pickup
    )
    if estimate is not None:
        inputs.travel_times["B", "C"] = estimate
    assert client.post("/v1/orders/first/assignments", json=PAIR).status_code == 201

    assert client.post("/v1/orders/second/assignments", json=PAIR).status_code == status
    assert ("second" in inputs.trips) == (status == 201)


def test_rejects_foreign_driver_without_creating_trip(
    stand: tuple[TestClient, AssignmentInputs],
) -> None:
    client, inputs = stand
    result = client.post("/v1/orders/first/assignments", json={**PAIR, "driver_id": "foreign"})

    assert result.status_code == 422
    assert not inputs.trips


def test_rejects_empty_interval_without_creating_trip(
    stand: tuple[TestClient, AssignmentInputs],
) -> None:
    client, inputs = stand
    order = inputs.orders["first"]
    inputs.orders["first"] = replace(order, ends_at=order.starts_at)

    assert client.post("/v1/orders/first/assignments", json=PAIR).status_code == 422
    assert not inputs.trips


def test_rejects_missing_order(stand: tuple[TestClient, AssignmentInputs]) -> None:
    client, inputs = stand

    assert client.post("/v1/orders/missing/assignments", json=PAIR).status_code == 404
    assert not inputs.trips
