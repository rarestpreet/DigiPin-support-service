"""One error envelope for every failure: {code, message, details?, traceId}."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from lockin_api.api.security import RateLimited
from lockin_api.core.errors import DomainError

STATUS_BY_CODE = {
    "VALIDATION_ERROR": 422,
    "COORDINATES_OUT_OF_BOUNDS": 422,
    "INVALID_DIGIPIN": 422,
    "ADDRESS_NOT_FOUND": 404,
    "GEOCODER_UNAVAILABLE": 502,
    "GEOCODER_RATE_LIMITED": 503,
    "PLACES_DISABLED": 503,
    "PLACE_NOT_FOUND": 404,
    "PLACE_LIMIT_REACHED": 409,
    "SHARE_NOT_FOUND": 404,
    "FEEDBACK_NOT_FOUND": 404,
    "FEEDBACK_LIMIT_REACHED": 409,
    "NOTE_NOT_FOUND": 404,
    "NOTE_LIMIT_REACHED": 409,
    "NOTE_CONFLICT": 409,
    "MISSING_API_KEY": 401,
    "INVALID_API_KEY": 401,
    "RATE_LIMITED": 429,
    "NOT_FOUND": 404,
    "METHOD_NOT_ALLOWED": 405,
    "INTERNAL_ERROR": 500,
}


def trace_id(request: Request) -> str:
    return getattr(request.state, "trace_id", "-")


def error_response(
    request: Request, code: str, message: str, details: object | None = None, headers=None
) -> JSONResponse:
    request.state.outcome = code
    body = {"code": code, "message": message, "traceId": trace_id(request)}
    if details is not None:
        body["details"] = details
    return JSONResponse(body, status_code=STATUS_BY_CODE.get(code, 500), headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        headers = {"Retry-After": str(exc.retry_after)} if isinstance(exc, RateLimited) else None
        return error_response(request, exc.code, exc.message, exc.details, headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
            for e in exc.errors()
        ]
        return error_response(request, "VALIDATION_ERROR", "the request is not valid", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "INTERNAL_ERROR")
        message = {404: "no such resource", 405: "method not allowed"}.get(
            exc.status_code, "the request could not be completed"
        )
        response = error_response(request, code, message)
        response.status_code = exc.status_code
        return response
