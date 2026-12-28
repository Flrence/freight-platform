"""HTTP contract of the system routes."""

from uuid import UUID

from fastapi.testclient import TestClient

from freight_platform.config import get_settings


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_does_not_resolve_runtime_dependencies(client: TestClient) -> None:
    def fail_if_called() -> None:
        raise AssertionError("Liveness must not resolve the settings dependency")

    client.app.dependency_overrides[get_settings] = fail_if_called

    response = client.get("/health")

    assert response.status_code == 200


def test_version_reports_configured_version(client: TestClient) -> None:
    response = client.get("/version")

    assert response.status_code == 200
    assert response.json() == {"version": "0.0.0-test", "environment": "test"}


def test_request_id_is_generated(client: TestClient) -> None:
    response = client.get("/health")

    assert UUID(response.headers["X-Request-Id"]).version == 4


def test_incoming_request_id_is_preserved(client: TestClient) -> None:
    response = client.get("/version", headers={"X-Request-Id": "client-check-1"})

    assert response.headers["X-Request-Id"] == "client-check-1"


def test_unknown_path_returns_404(client: TestClient) -> None:
    response = client.get("/nope")

    assert response.status_code == 404
    assert response.headers["X-Request-Id"]
