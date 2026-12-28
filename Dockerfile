FROM python:3.13-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Cache locked runtime dependencies separately from the service code.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md ./
COPY src/ ./src/
COPY alembic.ini ./
COPY migrations/ ./migrations/
RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 10001 appuser
USER appuser

ENV PATH="/app/.venv/bin:$PATH"
ARG APP_VERSION=0.0.0-dev
ENV APP_VERSION=$APP_VERSION
EXPOSE 8080

CMD ["python", "-m", "freight_platform"]
