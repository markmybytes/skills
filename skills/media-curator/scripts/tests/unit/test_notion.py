"""Tests for the Notion client."""

from __future__ import annotations

import io
import json
from email.message import Message
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from media_curator.services.notion import (
    NotionClient,
    NotionConfig,
    NotionError,
    rich_text,
    status,
)


class _Response(io.BytesIO):
    """Minimal response context manager."""


def test_get_page_sends_version_and_token(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"object":"page","id":"page-1"}')
    monkeypatch.setattr(client, "_opener", opener)

    page = client.get_page("page-1")

    request = opener.open.call_args.args[0]
    assert request.full_url == "https://api.notion.com/v1/pages/page-1"
    assert request.get_header("Authorization") == "Bearer secret"
    assert request.get_header("Notion-version") == "2026-12-01"
    assert page["id"] == "page-1"


def test_update_page_properties(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"object":"page","id":"page-1"}')
    monkeypatch.setattr(client, "_opener", opener)

    client.update_page_properties(
        "page-1",
        {"Status": status("Done"), "blocked_reason": rich_text("")},
    )

    request = opener.open.call_args.args[0]
    assert request.get_method() == "PATCH"
    payload = json.loads(request.data)
    assert payload["properties"]["Status"]["status"]["name"] == "Done"


def test_query_data_source(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"object":"list","results":[]}')
    monkeypatch.setattr(client, "_opener", opener)

    client.query_data_source("source-1", page_size=25)

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith("/v1/data_sources/source-1/query")
    assert json.loads(request.data)["page_size"] == 25


def test_rate_limit_error_includes_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    headers = Message()
    headers["Retry-After"] = "12"
    error = HTTPError(
        "https://api.notion.com/v1/pages/page-1",
        429,
        "Too Many Requests",
        headers,
        io.BytesIO(b'{"code":"rate_limited"}'),
    )
    opener.open.side_effect = error
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    with pytest.raises(NotionError, match="retry after 12s") as exc_info:
        client.get_page("page-1")

    assert exc_info.value.code == 429
    assert sleeps == [12.0, 12.0, 12.0]


def test_rich_text_keeps_empty_value_as_one_item() -> None:
    assert rich_text("")["rich_text"] == [{"text": {"content": ""}}]


def _http_error_notion(
    code: int, body: bytes = b"error", *, retry_after: str | None = None
) -> HTTPError:
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return HTTPError(
        "https://api.notion.com/v1/pages/page-1",
        code,
        "error",
        headers,
        io.BytesIO(body),
    )


def test_create_page_posts_data_source_parent(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"object":"page","id":"page-new"}')
    monkeypatch.setattr(client, "_opener", opener)

    page = client.create_page("source-1", {"Status": status("Downloading")})

    request = opener.open.call_args.args[0]
    assert request.full_url == "https://api.notion.com/v1/pages"
    assert request.get_method() == "POST"
    payload = json.loads(request.data)
    assert payload["parent"] == {"type": "data_source_id", "data_source_id": "source-1"}
    assert payload["properties"]["Status"]["status"]["name"] == "Downloading"
    assert page["id"] == "page-new"


def test_create_page_retries_5xx(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [
        _http_error_notion(500, b"boom"),
        _Response(b'{"object":"page","id":"page-new"}'),
    ]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    page = client.create_page("source-1", {})

    assert page["id"] == "page-new"
    assert opener.open.call_count == 2
    assert sleeps == [0.5]


def test_notion_rest_calls_retry_429_with_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [
        _http_error_notion(429, retry_after="2"),
        _Response(b'{"id":"page-1"}'),
    ]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    client.update_page_properties("page-1", {"Status": status("Done")})

    assert opener.open.call_count == 2
    assert sleeps == [2.0]


def test_query_data_source_post_is_retried_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [
        _http_error_notion(503, b"busy"),
        _Response(b'{"object":"list","results":[]}'),
    ]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    response = client.query_data_source("source-1")

    assert response["object"] == "list"
    assert opener.open.call_count == 2
    assert sleeps == [0.5]


def test_get_5xx_is_retried_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [
        _http_error_notion(503, b"busy"),
        _Response(b'{"object":"page","id":"page-1"}'),
    ]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    page = client.get_page("page-1")

    assert page["id"] == "page-1"
    assert opener.open.call_count == 2
    assert sleeps == [0.5]


def test_patch_5xx_is_retried_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [
        _http_error_notion(502, b"bad"),
        _Response(b'{"object":"page","id":"page-1"}'),
    ]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    client.update_page_properties("page-1", {"Status": status("done")})

    assert opener.open.call_count == 2
    assert sleeps == [0.5]


def test_404_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [_http_error_notion(404, b"missing")]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    with pytest.raises(NotionError, match="HTTP 404") as exc_info:
        client.get_page("page-1")

    assert exc_info.value.code == 404
    assert opener.open.call_count == 1
    assert sleeps == []


def test_429_honors_retry_after_and_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [
        _http_error_notion(429, retry_after="3"),
        _Response(b'{"object":"page","id":"page-1"}'),
    ]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    page = client.get_page("page-1")

    assert page["id"] == "page-1"
    assert sleeps == [3.0]
