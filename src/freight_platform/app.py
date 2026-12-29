"""Application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
import structlog
from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware

from freight_platform.api import assignments, system
from freight_platform.api.errors import install_error_handlers
from freight_platform.api.middleware import request_context
from freight_platform.config import Settings, get_settings
from freight_platform.logging import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the service with validated runtime settings."""
    runtime_settings = settings if settings is not None else get_settings()
    configure_logging(runtime_settings.log_level, runtime_settings.environment)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # A lazy pool keeps liveness independent of PostgreSQL.
        async with asyncpg.create_pool(
            str(runtime_settings.database_url),
            min_size=0,
            max_size=10,
            timeout=5,
            command_timeout=5,
        ) as pool:
            app.state.assignment_pool = pool
            structlog.get_logger().info("assignment_pool_started")
            yield
        structlog.get_logger().info("assignment_pool_closed")

    app = FastAPI(
        title="Freight Platform API", version=runtime_settings.app_version, lifespan=lifespan
    )
    app.state.assignment_inputs = None
    install_error_handlers(app)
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
