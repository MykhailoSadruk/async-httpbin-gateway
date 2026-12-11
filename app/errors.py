import logging

import httpx
from fastapi import HTTPException

logger = logging.getLogger("app.upstream")

UPSTREAM_ERRORS: tuple[tuple[type[httpx.HTTPError], int, str], ...] = (
    (httpx.TimeoutException, 504, "upstream timeout"),
    (httpx.HTTPError, 502, "upstream unavailable"),
)


def exception_to_http(exc: Exception) -> HTTPException | None:
    for exc_type, status, detail in UPSTREAM_ERRORS:
        if isinstance(exc, exc_type):
            logger.warning("%s %s", type(exc).__name__, status)
            return HTTPException(status_code=status, detail=detail)
    return None


def map_status(status_code: int) -> tuple[int, str] | None:
    if status_code < 400:
        return None
    if status_code >= 500:
        return 502, "upstream error"
    return status_code, "upstream rejected the request"
