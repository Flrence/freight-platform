"""Composition root for HTTP-facing assignment services."""

from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

from fastapi import Request

from freight_platform.execution.adapters import AssignmentInputs, log_assignment
from freight_platform.execution.application import (
    AssignmentCommand,
    AssignTrip,
    PersistAssignment,
    travel_policy,
)
from freight_platform.execution.postgres import assignment_transaction


def assignment_service(request: Request) -> AssignmentCommand:
    store: AssignmentInputs | None = request.app.state.assignment_inputs
    if store is not None:
        return AssignTrip(
            store, lambda: datetime.now(UTC), uuid4, log_assignment, travel_policy(store.estimate)
        )
    return PersistAssignment(
        partial(assignment_transaction, request.app.state.assignment_pool),
        lambda: datetime.now(UTC),
        uuid4,
        log_assignment,
        travel_policy(lambda source, target: None),
    )
