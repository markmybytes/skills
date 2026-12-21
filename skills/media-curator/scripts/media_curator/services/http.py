"""Shared retry helper for the qBittorrent and Notion HTTP clients."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.request import OpenerDirector, Request

DEFAULT_ATTEMPTS = 3
BASE_BACKOFF_SECONDS = 0.5
RETRYABLE_METHODS = frozenset({"GET", "PATCH"})


class HTTPStatusError(RuntimeError):
    """Raised when an HTTP response has a non-success status code."""

    def __init__(self, code: int, detail: str, *, retry_after: float | None = None) -> None:
        self.code = code
        self.detail = detail
        self.retry_after = retry_after
        super().__init__(f"HTTP {code}: {detail}")


def is_retryable_method(method: str) -> bool:
    """Only read-only GETs and idempotent PATCHes may be retried."""
    return method.upper() in RETRYABLE_METHODS


def _retry_after_seconds(exc: HTTPError) -> float | None:
    """Parse a Retry-After header as seconds or an HTTP date."""
    headers = exc.headers
    if headers is None:
        return None
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    text = str(raw).strip()
    try:
        return max(0.0, float(text))
    except ValueError:
        pass
    try:
        target = parsedate_to_datetime(text)
    except TypeError, ValueError:
        return None
    if target.tzinfo is None:
        target = target.replace(tzinfo=UTC)
    return max(0.0, (target - datetime.now(UTC)).total_seconds())


def _backoff(attempt: int) -> float:
    """Exponential backoff for a 1-based attempt number."""
    return BASE_BACKOFF_SECONDS * float(2 ** (attempt - 1))


def request_with_retry(
    opener: OpenerDirector,
    request: Request,
    *,
    timeout: float,
    attempts: int = DEFAULT_ATTEMPTS,
    retry: bool = True,
    sleep: Callable[[float], None] | None = None,
) -> bytes:
    """Open ``request`` and return the body, retrying transient failures.

    Timeouts, URLErrors, connection resets, 5xx responses and 429 responses are
    retried up to ``attempts`` times with exponential backoff; 429 honors the
    ``Retry-After`` header. Other 4xx responses raise immediately. Callers with
    non-idempotent requests pass ``retry=False``.
    """
    waiter = sleep or time.sleep
    attempt = 1
    while True:
        try:
            with opener.open(request, timeout=timeout) as response:
                body: bytes = response.read()
                return body
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            retry_after = _retry_after_seconds(exc)
            retryable = exc.code == 429 or 500 <= exc.code < 600
            if not retry or not retryable or attempt >= attempts:
                raise HTTPStatusError(exc.code, detail, retry_after=retry_after) from exc
            wait = retry_after if exc.code == 429 and retry_after is not None else _backoff(attempt)
            waiter(wait)
        except URLError, TimeoutError, ConnectionResetError:
            if not retry or attempt >= attempts:
                raise
            waiter(_backoff(attempt))
        attempt += 1
