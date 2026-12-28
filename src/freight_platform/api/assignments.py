"""M08 baseline: one HTTP handler for primary trip assignment."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(tags=["execution"])


@dataclass(frozen=True)
class AcceptedOrder:
    company_id: str
    starts_at: datetime
    ends_at: datetime
    pickup: str
    dropoff: str
    compatible_vehicles: frozenset[str]


class AssignmentRequest(BaseModel):
    driver_id: str
    vehicle_id: str


class AssignmentResponse(AssignmentRequest):
    trip_id: UUID
    order_id: str
    starts_at: datetime
    ends_at: datetime


@dataclass
class AssignmentInputs:
    """Local stand-ins for Ordering, Catalog and the travel-time provider."""

    orders: dict[str, AcceptedOrder] = field(default_factory=dict)
    drivers: dict[str, str] = field(default_factory=dict)
    vehicles: dict[str, str] = field(default_factory=dict)
    travel_times: dict[tuple[str, str], timedelta] = field(default_factory=dict)
    trips: dict[str, AssignmentResponse] = field(default_factory=dict)


@router.post("/v1/orders/{order_id}/assignments", status_code=201)
async def create_assignment(
    order_id: str, payload: AssignmentRequest, request: Request
) -> AssignmentResponse:
    """Create the first assignment for an accepted order."""
    inputs: AssignmentInputs = request.app.state.assignment_inputs
    order = inputs.orders.get(order_id)
    if order is None:
        raise HTTPException(404, "Accepted order not found")
    if order.ends_at <= order.starts_at:
        raise HTTPException(422, "Invalid planned interval")
    if datetime.now(UTC) >= order.starts_at or order_id in inputs.trips:
        raise HTTPException(409, "Primary assignment is closed")
    if (
        inputs.drivers.get(payload.driver_id) != order.company_id
        or inputs.vehicles.get(payload.vehicle_id) != order.company_id
        or payload.vehicle_id not in order.compatible_vehicles
    ):
        raise HTTPException(422, "Resources are not eligible")

    for existing in inputs.trips.values():
        if existing.driver_id != payload.driver_id and existing.vehicle_id != payload.vehicle_id:
            continue
        if order.starts_at < existing.ends_at and existing.starts_at < order.ends_at:
            raise HTTPException(409, "A resource is already assigned in this interval")
        existing_order = inputs.orders[existing.order_id]
        if existing.ends_at <= order.starts_at:
            source, target = existing_order.dropoff, order.pickup
            gap = order.starts_at - existing.ends_at
        else:
            source, target = order.dropoff, existing_order.pickup
            gap = existing.starts_at - order.ends_at
        if source != target:
            duration = inputs.travel_times.get((source, target))
            if duration is None:
                raise HTTPException(503, "Travel time is unavailable")
            if gap < duration:
                raise HTTPException(409, "A resource cannot reach the next pickup in time")

    assignment = AssignmentResponse(
        trip_id=uuid4(),
        order_id=order_id,
        driver_id=payload.driver_id,
        vehicle_id=payload.vehicle_id,
        starts_at=order.starts_at,
        ends_at=order.ends_at,
    )
    inputs.trips[order_id] = assignment
    structlog.get_logger().info("trip_assigned")
    return assignment
