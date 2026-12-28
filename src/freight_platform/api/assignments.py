"""HTTP boundary for primary trip assignment."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from freight_platform.api.dependencies import assignment_service
from freight_platform.execution.adapters import AssignmentInputs as AssignmentInputs
from freight_platform.execution.application import AssignmentCommand
from freight_platform.execution.domain import (
    AcceptedOrder as AcceptedOrder,
)
from freight_platform.execution.domain import (
    Assignment,
    AssignmentConflictError,
    AssignmentError,
    AssignmentStorageUnavailableError,
    InvalidAssignmentError,
    OrderNotFoundError,
    TravelTimeUnavailableError,
)

router = APIRouter(tags=["execution"])
_ERROR_STATUS: dict[type[AssignmentError], int] = {
    OrderNotFoundError: 404,
    InvalidAssignmentError: 422,
    AssignmentConflictError: 409,
    TravelTimeUnavailableError: 503,
    AssignmentStorageUnavailableError: 503,
}


class AssignmentRequest(BaseModel):
    driver_id: str
    vehicle_id: str


class AssignmentResponse(AssignmentRequest):
    trip_id: UUID
    order_id: str
    starts_at: datetime
    ends_at: datetime


@router.post("/v1/orders/{order_id}/assignments", status_code=201)
async def create_assignment(
    order_id: str,
    payload: AssignmentRequest,
    service: Annotated[AssignmentCommand, Depends(assignment_service)],
) -> AssignmentResponse:
    """Create the first assignment for an accepted order."""
    try:
        trip = await service.assign(order_id, Assignment(payload.driver_id, payload.vehicle_id))
    except AssignmentError as error:
        raise HTTPException(_ERROR_STATUS[type(error)], str(error)) from error
    return AssignmentResponse(
        trip_id=trip.trip_id,
        order_id=trip.order_id,
        driver_id=trip.assignment.driver_id,
        vehicle_id=trip.assignment.vehicle_id,
        starts_at=trip.period.starts_at,
        ends_at=trip.period.ends_at,
    )
