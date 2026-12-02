"""Tests for the Jellyfin client."""

from __future__ import annotations

import io
import json
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from media_curator.services.jellyfin import (
    JellyfinClient,
    JellyfinConfig,
    JellyfinError,
    JellyfinItem,
)


class _Response(io.BytesIO):
    """Minimal response context manager."""


def test_item_from_dict() -> None:
    item = JellyfinItem.from_dict(
        {
            "Id": "item-1",
            "Name": "Episode",
            "Type": "Episode",
            "Path": "/library/Show/Season 02/Show - S02E03.mkv",
            "ParentIndexNumber": 2,
            "IndexNumber": 3,
        }
    )

    assert item.season == 2
    assert item.episode == 3
    assert item.path is not None


def test_refresh_posts_with_token(monkeypatch: pytest.MonkeyPatch) -> None:
    client = JellyfinClient(JellyfinConfig("http://localhost:8096", "secret"))
    opener = Mock()
    opener.open.return_value = _Response(b"")
    monkeypatch.setattr(client, "_opener", opener)

    client.refresh_library()

    request = opener.open.call_args.args[0]
    assert request.full_url == "http://localhost:8096/Library/Refresh"
    assert request.get_method() == "POST"
    assert request.get_header("X-emby-token") == "secret"


def test_episodes_query_and_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    client = JellyfinClient(JellyfinConfig("http://localhost:8096", "secret", "user-1"))
    opener = Mock()
    opener.open.return_value = _Response(
        json.dumps(
            {
                "Items": [
                    {
                        "Id": "item-1",
                        "Name": "Episode",
                        "Type": "Episode",
                        "ParentIndexNumber": 0,
                        "IndexNumber": 2,
                    }
                ]
            }
        ).encode()
    )
    monkeypatch.setattr(client, "_opener", opener)

    items = client.episodes()

    request = opener.open.call_args.args[0]
    assert "IncludeItemTypes=Episode" in request.full_url
    assert "UserId=user-1" in request.full_url
    assert "ParentIndexNumber" in request.full_url
    assert items[0].season == 0
    assert items[0].episode == 2


def test_http_error_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    client = JellyfinClient(JellyfinConfig("http://localhost:8096", "wrong"))
    opener = Mock()
    error = HTTPError(
        "http://localhost:8096/Library/Refresh",
        401,
        "Unauthorized",
        {},
        io.BytesIO(b"bad token"),
    )
    opener.open.side_effect = error
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(JellyfinError, match="HTTP 401"):
        client.refresh_library()
