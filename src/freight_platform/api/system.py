"""System endpoints: liveness and version."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from freight_platform.config import Environment, Settings, get_settings

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    """Liveness response, independent of external services."""

    status: Literal["ok"] = "ok"


class VersionResponse(BaseModel):
    """Version and environment of the running service."""

    version: str = Field(examples=["1.2.3"])
    environment: Environment = Field(examples=["production"])


@router.get("/health", response_model=HealthResponse, summary="Liveness probe")
async def health() -> HealthResponse:
    """Report that the process is alive without checking dependencies."""
    return HealthResponse()


@router.get("/version", response_model=VersionResponse, summary="Running version")
async def version(settings: Annotated[Settings, Depends(get_settings)]) -> VersionResponse:
    """Report the configured application version and environment."""
    return VersionResponse(version=settings.app_version, environment=settings.environment)
