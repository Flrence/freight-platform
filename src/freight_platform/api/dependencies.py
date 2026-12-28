"""Composition root for HTTP-facing assignment services."""

from datetime import UTC, datetime
from uuid import uuid4

from fastapi import Request

from freight_platform.execution.adapters import AssignmentInputs, log_assignment
from freight_platform.execution.application import AssignTrip, travel_policy


def assignment_service(request: Request) -> AssignTrip:
    store: AssignmentInputs = request.app.state.assignment_inputs
    return AssignTrip(
        store, lambda: datetime.now(UTC), uuid4, log_assignment, travel_policy(store.estimate)
    )
