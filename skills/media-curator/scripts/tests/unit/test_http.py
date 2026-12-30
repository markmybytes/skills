"""Tests for the shared HTTP retry helper."""

from __future__ import annotations

import io
from email.message import Message
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from media_curator.services.http import (
    HTTPStatusError,
    is_retryable_method,
    request_with_retry,
)


class _Response(io.BytesIO):
    """Minimal response context manager."""


class _ScriptedOpener:
    """Return or raise scripted outcomes, one per open call."""

    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls = 0

    def open(self, request: Request, *, timeout: float) -> _Response:
        assert request.full_url == "https://example.test/x"
        assert timeout == 5.0
        outcome = self.outcomes[self.calls]
        self.calls += 1
        if isinstance(outcome, BaseException):
            raise outcome
        assert isinstance(outcome, bytes)
        return _Response(outcome)


def _error(code: int, body: bytes = b"", **headers: str) -> HTTPError:
    message = Message()
    for key, value in headers.items():
        message[key.replace("_", "-")] = value
    return HTTPError(
        "https://example.test/x",
        code,
        "error",
        message,
        io.BytesIO(body),
    )


def _request() -> Request:
    return Request("https://example.test/x")


def test_success_returns_body_without_sleep() -> None:
    opener: Any = _ScriptedOpener([b"ok"])
    sleeps: list[float] = []

    body = request_with_retry(opener, _request(), timeout=5.0, sleep=sleeps.append)

    assert body == b"ok"
    assert sleeps == []
    assert opener.calls == 1


def test_5xx_retries_with_backoff_then_succeeds() -> None:
    opener: Any = _ScriptedOpener([_error(503), _error(500, b"oops"), b"ok"])
    sleeps: list[float] = []

    body = request_with_retry(opener, _request(), timeout=5.0, attempts=3, sleep=sleeps.append)

    assert body == b"ok"
    assert opener.calls == 3
    assert sleeps == [0.5, 1.0]


def test_default_attempts_allows_three_retries() -> None:
    opener: Any = _ScriptedOpener([_error(503), _error(503), _error(503), b"ok"])
    sleeps: list[float] = []

    body = request_with_retry(opener, _request(), timeout=5.0, sleep=sleeps.append)

    assert body == b"ok"
    assert opener.calls == 4
    assert sleeps == [0.5, 1.0, 2.0]


def test_5xx_honors_retry_after_header() -> None:
    opener: Any = _ScriptedOpener([_error(503, Retry_After="4"), b"ok"])
    sleeps: list[float] = []

    body = request_with_retry(opener, _request(), timeout=5.0, sleep=sleeps.append)

    assert body == b"ok"
    assert sleeps == [4.0]


def test_5xx_exhausts_attempts_with_status_error() -> None:
    opener: Any = _ScriptedOpener([_error(502, b"bad gateway") for _ in range(3)])
    sleeps: list[float] = []

    with pytest.raises(HTTPStatusError) as exc_info:
        request_with_retry(opener, _request(), timeout=5.0, attempts=3, sleep=sleeps.append)

    assert exc_info.value.code == 502
    assert exc_info.value.detail == "bad gateway"
    assert opener.calls == 3
    assert len(sleeps) == 2


def test_other_4xx_is_not_retried() -> None:
    opener: Any = _ScriptedOpener([_error(404, b"missing")])
    sleeps: list[float] = []

    with pytest.raises(HTTPStatusError) as exc_info:
        request_with_retry(opener, _request(), timeout=5.0, attempts=3, sleep=sleeps.append)

    assert exc_info.value.code == 404
    assert exc_info.value.detail == "missing"
    assert opener.calls == 1
    assert sleeps == []


def test_429_honors_retry_after_header() -> None:
    opener: Any = _ScriptedOpener([_error(429, Retry_After="7"), b"ok"])
    sleeps: list[float] = []

    body = request_with_retry(opener, _request(), timeout=5.0, attempts=3, sleep=sleeps.append)

    assert body == b"ok"
    assert sleeps == [7.0]
    assert opener.calls == 2


def test_429_without_retry_after_uses_backoff() -> None:
    opener: Any = _ScriptedOpener([_error(429), b"ok"])
    sleeps: list[float] = []

    request_with_retry(opener, _request(), timeout=5.0, attempts=3, sleep=sleeps.append)

    assert sleeps == [0.5]


def test_retry_after_survives_exhausted_429() -> None:
    opener: Any = _ScriptedOpener([_error(429, Retry_After="3") for _ in range(3)])
    sleeps: list[float] = []

    with pytest.raises(HTTPStatusError) as exc_info:
        request_with_retry(opener, _request(), timeout=5.0, attempts=3, sleep=sleeps.append)

    assert exc_info.value.code == 429
    assert exc_info.value.retry_after == 3.0
    assert sleeps == [3.0, 3.0]


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError("timed out"),
        URLError("unreachable"),
        ConnectionResetError("reset"),
    ],
)
def test_transient_transport_errors_retry_with_backoff(failure: BaseException) -> None:
    opener: Any = _ScriptedOpener([failure, failure, failure])
    sleeps: list[float] = []

    with pytest.raises(type(failure)):
        request_with_retry(opener, _request(), timeout=5.0, attempts=3, sleep=sleeps.append)

    assert opener.calls == 3
    assert sleeps == [0.5, 1.0]


def test_retry_false_raises_immediately() -> None:
    opener: Any = _ScriptedOpener([_error(503), b"ok"])
    sleeps: list[float] = []

    with pytest.raises(HTTPStatusError) as exc_info:
        request_with_retry(
            opener,
            _request(),
            timeout=5.0,
            attempts=3,
            retry=False,
            sleep=sleeps.append,
        )

    assert exc_info.value.code == 503
    assert opener.calls == 1
    assert sleeps == []


def test_only_get_and_patch_are_retryable_methods() -> None:
    assert is_retryable_method("GET")
    assert is_retryable_method("patch")
    assert not is_retryable_method("POST")
    assert not is_retryable_method("DELETE")
    assert not is_retryable_method("PUT")
