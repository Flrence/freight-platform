"""Application factory."""

import structlog
from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware

from freight_platform.api import assignments, system
from freight_platform.api.middleware import request_context
from freight_platform.config import Settings, get_settings
from freight_platform.logging import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the service with validated runtime settings."""
    runtime_settings = settings if settings is not None else get_settings()
    configure_logging(runtime_settings.log_level, runtime_settings.environment)

    app = FastAPI(title="Freight Platform API", version=runtime_settings.app_version)
    app.state.assignment_inputs = assignments.AssignmentInputs()
    app.add_middleware(BaseHTTPMiddleware, dispatch=request_context)
    app.include_router(system.router)
    app.include_router(assignments.router)
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: runtime_settings

    structlog.get_logger().info(
        "service_started",
        version=runtime_settings.app_version,
        environment=runtime_settings.environment,
        port=runtime_settings.port,
    )
    return app
