"""Start an isolated, loopback-only HTTP demo with synthetic assignment data."""

from datetime import UTC, datetime, timedelta

import uvicorn
from pydantic import PostgresDsn

from freight_platform.app import create_app
from freight_platform.config import Settings
from freight_platform.execution.adapters import AssignmentInputs
from freight_platform.execution.domain import AcceptedOrder


def main() -> None:
    # Pydantic's generated signature does not expose BaseSettings control keywords.
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        port=8081,
        environment="development",
        log_level="info",
        app_version="0.0.0-demo",
        database_url=PostgresDsn("postgresql://demo:demo@127.0.0.1:1/freight"),
    )
    starts = datetime.now(UTC) + timedelta(days=1)
    order = AcceptedOrder(
        "demo-carrier", starts, starts + timedelta(hours=2), "A", "B", frozenset({"vehicle-1"})
    )
    app = create_app(settings)
    app.state.assignment_inputs = AssignmentInputs(
        orders={"demo-1": order, "demo-2": order},
        drivers={"driver-1": "demo-carrier"},
        vehicles={"vehicle-1": "demo-carrier"},
    )
    uvicorn.run(app, host="127.0.0.1", port=settings.port, log_config=None, access_log=False)


if __name__ == "__main__":
    main()
