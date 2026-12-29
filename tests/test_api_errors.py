"""Verify the shared RFC 9457 error contract."""

import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from freight_platform.app import create_app
from freight_platform.config import Settings


def test_invalid_assignment_lists_fields_without_input(client: TestClient) -> None:
    response = client.post(
        "/v1/orders/example/assignments", json={"driver_id": {"value": "do-not-echo"}}
    )
    assert response.status_code == 422
    assert response.headers["Content-Type"] == "application/problem+json"
    assert response.json() == {
        "type": "urn:freight:problem:invalid-input",
        "title": "Invalid request",
        "status": 422,
        "request_id": response.headers["X-Request-ID"],
        "errors": [
            {"field": "/driver_id", "message": "Expected a string"},
            {"field": "/vehicle_id", "message": "Field is required"},
        ],
    }


def test_malformed_json_is_a_problem(client: TestClient) -> None:
    response = client.post(
        "/v1/orders/example/assignments",
        content='{"driver_id":',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": "", "message": "Malformed JSON"}]


def test_method_not_allowed_preserves_allow_header(client: TestClient) -> None:
    response = client.post("/health")
    assert response.status_code == 405
    assert response.headers["Allow"] == "GET"
    assert response.json()["type"] == "about:blank"
    assert response.json()["status"] == 405


@pytest.mark.parametrize(
    ("status", "name", "value"),
    [(401, "WWW-Authenticate", "Bearer"), (429, "Retry-After", "60")],
)
def test_http_error_preserves_protocol_headers(
    client: TestClient, status: int, name: str, value: str
) -> None:
    @client.app.get("/test-http-error")
    async def fail() -> None:
        raise HTTPException(status, headers={name: value})

    response = client.get("/test-http-error")
    assert response.status_code == status
    assert response.headers[name] == value
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_unexpected_error_is_safe_and_correlated(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    app = create_app(settings)

    @app.get("/test-unexpected")
    async def fail() -> None:
        raise RuntimeError("internal detail must not be sent")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/test-unexpected", headers={"X-Request-ID": "test-internal-error"})
    assert response.status_code == 500
    assert response.headers["Content-Type"] == "application/problem+json"
    assert response.headers["X-Request-ID"] == "test-internal-error"
    assert response.json() == {
        "type": "urn:freight:problem:internal-error",
        "title": "Internal server error",
        "status": 500,
        "request_id": "test-internal-error",
    }
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert any(
        event["event"] == "request_failed" and event["request_id"] == "test-internal-error"
        for event in logged
    )
