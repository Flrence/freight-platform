"""Entry point: python -m freight_platform."""

import uvicorn

from freight_platform.config import get_settings


def main() -> None:
    """Validate settings before starting the HTTP server."""
    settings = get_settings()
    uvicorn.run(
        "freight_platform.app:create_app",
        factory=True,
        host="0.0.0.0",  # Accept published connections inside a container.
        port=settings.port,
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    main()
