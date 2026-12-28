"""Unwired PostgreSQL adapter skeleton for the next lab (M09)."""

from collections.abc import Iterable

from freight_platform.execution.application import AssignmentStore
from freight_platform.execution.domain import AcceptedOrder, Assignment, Trip

_DEFERRED = "PostgreSQL assignment storage is deferred until M09"


class PostgresAssignmentStore(AssignmentStore):
    """Reserve the port boundary without selecting a driver or executing SQL."""

    def __init__(self, connection: object) -> None:
        self._connection = connection

    def order(self, order_id: str) -> AcceptedOrder | None:
        raise NotImplementedError(_DEFERRED)

    def assigned(self, order_id: str) -> bool:
        raise NotImplementedError(_DEFERRED)

    def eligible(self, order: AcceptedOrder, pair: Assignment) -> bool:
        raise NotImplementedError(_DEFERRED)

    def schedule(self) -> Iterable[tuple[Trip, AcceptedOrder]]:
        raise NotImplementedError(_DEFERRED)

    def add(self, trip: Trip) -> None:
        raise NotImplementedError(_DEFERRED)
