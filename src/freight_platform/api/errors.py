"""Translate application and HTTP errors to RFC 9457 responses."""

from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from typing import TypedDict
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from freight_platform.api.middleware import REQUEST_ID_HEADER
from freight_platform.execution.domain import (
    AssignmentConflictError,
    AssignmentError,
    AssignmentStorageUnavailableError,
    InvalidAssignmentError,
    OrderNotFoundError,
    ResourceBusyError,
    TravelTimeUnavailableError,
)


@dataclass(frozen=True)
class Problem:
    status: int
    slug: str
    title: str


class FieldError(TypedDict):
    field: str
    message: str


_BY_STATUS = {
    401: Problem(401, "unauthenticated", "Authentication required"),
    403: Problem(403, "forbidden", "Operation forbidden"),
    404: Problem(404, "not-found", "Resource not found"),
    409: Problem(409, "conflict", "Conflict with current state"),
    422: Problem(422, "invalid-input", "Invalid request"),
    429: Problem(429, "rate-limit", "Too many attempts"),
    500: Problem(500, "internal-error", "Internal server error"),
    503: Problem(503, "unavailable", "Service unavailable"),
}
_BY_ASSIGNMENT_ERROR: dict[type[Exception], Problem] = {
    OrderNotFoundError: _BY_STATUS[404],
    InvalidAssignmentError: _BY_STATUS[422],
    AssignmentConflictError: _BY_STATUS[409],
    ResourceBusyError: Problem(409, "resource-busy", "Resource is already assigned"),
    TravelTimeUnavailableError: _BY_STATUS[503],
    AssignmentStorageUnavailableError: _BY_STATUS[503],
}
_VALIDATION_MESSAGES = {
    "missing": "Field is required",
    "extra_forbidden": "Unexpected field",
    "json_invalid": "Malformed JSON",
    "string_type": "Expected a string",
    "int_parsing": "Expected an integer",
    "uuid_parsing": "Expected a UUID",
}


def _response(
    request: Request,
    problem: Problem,
    *,
    fields: list[FieldError] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or str(uuid4())
    content: dict[str, object] = {
        "type": f"urn:freight:problem:{problem.slug}" if problem.slug else "about:blank",
        "title": problem.title,
        "status": problem.status,
        "request_id": request_id,
    }
    if fields is not None:
        content["errors"] = fields
    protocol_headers = {
        key: value
        for key, value in (headers or {}).items()
        if key.lower() not in {"content-type", "content-length"}
    }
    response = JSONResponse(
        status_code=problem.status,
        content=content,
        media_type="application/problem+json",
        headers=protocol_headers,
    )
    response.headers[REQUEST_ID_HEADER] = request_id
    return response


def _http_error(request: Request, error: HTTPException) -> JSONResponse:
    problem = _BY_STATUS.get(error.status_code)
    if problem is None:
        try:
            title = HTTPStatus(error.status_code).phrase
        except ValueError:
            title = "HTTP error"
        problem = Problem(error.status_code, "", title)
    return _response(request, problem, headers=error.headers)


def _field_pointer(location: tuple[str | int, ...]) -> str:
    if location[:1] == ("body",):
        location = location[1:]
    return "".join("/" + str(part).replace("~", "~0").replace("/", "~1") for part in location)


def _validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    fields: list[FieldError] = [
        {
            "field": "" if item["type"] == "json_invalid" else _field_pointer(item["loc"]),
            "message": _VALIDATION_MESSAGES.get(item["type"], "Invalid field value"),
        }
        for item in error.errors()
    ]
    return _response(request, _BY_STATUS[422], fields=fields)


async def _server_error(request: Request, error: Exception) -> JSONResponse:
    return _response(request, _BY_STATUS[500])


async def _known_error(request: Request, error: Exception) -> JSONResponse:
    if isinstance(error, RequestValidationError):
        return _validation_error(request, error)
    if isinstance(error, HTTPException):
        return _http_error(request, error)
    return _response(request, _BY_ASSIGNMENT_ERROR.get(type(error), _BY_STATUS[500]))


def install_error_handlers(app: FastAPI) -> None:
    for kind in (AssignmentError, HTTPException, RequestValidationError):
        app.add_exception_handler(kind, _known_error)
    app.add_exception_handler(Exception, _server_error)
