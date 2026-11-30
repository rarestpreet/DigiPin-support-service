"""Trace id, request logging and rate-limit headers for every request."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("digipin_api.request")


def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def trace_and_log(request: Request, call_next):
        request.state.trace_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled error", extra={"traceId": request.state.trace_id})
            request.state.outcome = "INTERNAL_ERROR"
            response = JSONResponse(
                {
                    "code": "INTERNAL_ERROR",
                    "message": "something went wrong",
                    "traceId": request.state.trace_id,
                },
                status_code=500,
            )

        response.headers["X-Trace-Id"] = request.state.trace_id
        limit = getattr(request.state, "rate_limit", None)
        if limit:
            response.headers["X-RateLimit-Limit"] = str(limit[0])
            response.headers["X-RateLimit-Remaining"] = str(limit[1])

        route = request.scope.get("route")
        status = response.status_code
        logger.info(
            "request",
            extra={
                "traceId": request.state.trace_id,
                "method": request.method,
                "endpoint": getattr(route, "path", "unmatched"),
                "status": status,
                "durationMs": round((time.perf_counter() - started) * 1000, 1),
                "clientIp": request.client.host if request.client else "-",
                "apiKey": getattr(request.state, "api_key_name", "-"),
                "outcome": getattr(request.state, "outcome", "ok" if status < 400 else "error"),
            },
        )
        return response
