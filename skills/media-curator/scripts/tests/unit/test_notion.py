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
    assert request.get_header("Notion-version") == "2026-03-11"
    assert page["id"] == "page-1"


def test_update_page_properties(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"object":"page","id":"page-1"}')
    monkeypatch.setattr(client, "_opener", opener)

    client.update_page_properties(
        "page-1",
        {"狀態": status("完成"), "阻塞原因": rich_text("")},
    )

    request = opener.open.call_args.args[0]
    assert request.get_method() == "PATCH"
    payload = json.loads(request.data)
    assert payload["properties"]["狀態"]["status"]["name"] == "完成"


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

    with pytest.raises(NotionError, match="retry after 12s"):
        client.get_page("page-1")
