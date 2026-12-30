"""Tests for the Notion client."""

from __future__ import annotations

import io
import json
from email.message import Message
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from media_curator.services.notion import (
    MAX_FILE_UPLOAD_BYTES,
    NotionClient,
    NotionConfig,
    NotionError,
    check_upload_file,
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
        {"狀態": status("Done"), "blocked_reason": rich_text("")},
    )

    request = opener.open.call_args.args[0]
    assert request.get_method() == "PATCH"
    payload = json.loads(request.data)
    assert payload["properties"]["狀態"]["status"]["name"] == "Done"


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


def _record_requests(client: NotionClient, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def fake_request(path: str, **kwargs: Any) -> dict[str, Any]:
        calls.append({"path": path, **kwargs})
        return {"id": "upload-1", "status": "pending"}

    monkeypatch.setattr(client, "_request", fake_request)
    return calls


def test_create_file_upload(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    calls = _record_requests(client, monkeypatch)

    upload = client.create_file_upload(
        filename="release.torrent",
        content_type="application/x-bittorrent",
    )

    assert upload["id"] == "upload-1"
    assert calls[0]["path"] == "/v1/file_uploads"
    assert calls[0]["method"] == "POST"
    assert calls[0]["payload"] == {
        "mode": "single_part",
        "filename": "release.torrent",
        "content_type": "application/x-bittorrent",
    }


def test_send_file_upload_posts_multipart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    torrent = tmp_path / "release.torrent"
    torrent.write_bytes(b"d8:announce0:e")
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"id":"upload-1","status":"uploaded"}')
    monkeypatch.setattr(client, "_opener", opener)

    client.send_file_upload("upload-1", torrent)

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith("/v1/file_uploads/upload-1/send")
    assert request.get_header("Notion-version") == "2026-12-01"
    assert request.get_header("Content-type").startswith("multipart/form-data; boundary=")
    assert b'name="file"' in request.data
    assert b"application/x-bittorrent" in request.data
    assert b"d8:announce0:e" in request.data
    assert request.data.endswith(b"--\r\n")


def test_attach_file_to_page_builds_files_property(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"id":"page-1"}')
    monkeypatch.setattr(client, "_opener", opener)

    client.attach_file_to_page(
        "page-1",
        "upload-1",
        filename="release.torrent",
        property_name="Torrent 檔案",
    )

    request = opener.open.call_args.args[0]
    assert request.get_method() == "PATCH"
    payload = json.loads(request.data)
    assert payload["properties"]["Torrent 檔案"] == {
        "type": "files",
        "files": [
            {
                "type": "file_upload",
                "file_upload": {"id": "upload-1"},
                "name": "release.torrent",
            }
        ],
    }


def test_upload_file_to_property_runs_create_send_attach(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    torrent = tmp_path / "release.torrent"
    torrent.write_bytes(b"d4:info")
    client = NotionClient(NotionConfig("secret"))
    steps: list[str] = []

    def create(**_: Any) -> dict[str, Any]:
        steps.append("create")
        return {"id": "upload-1", "status": "pending"}

    def send(upload_id: str, path: Path, **_: Any) -> dict[str, Any]:
        steps.append("send")
        assert upload_id == "upload-1"
        assert path == torrent
        return {"id": upload_id, "status": "uploaded"}

    def attach(page_id: str, upload_id: str, **kwargs: Any) -> dict[str, Any]:
        steps.append("attach")
        assert (page_id, upload_id) == ("page-1", "upload-1")
        assert kwargs["property_name"] == "Torrent 檔案"
        return {"id": page_id}

    monkeypatch.setattr(client, "create_file_upload", create)
    monkeypatch.setattr(client, "send_file_upload", send)
    monkeypatch.setattr(client, "attach_file_to_page", attach)

    result = client.upload_file_to_property("page-1", torrent, property_name="Torrent 檔案")

    assert steps == ["create", "send", "attach"]
    assert result["file_upload_id"] == "upload-1"
    assert result["filename"] == "release.torrent"
    assert result["size"] == len(b"d4:info")
    assert result["property"] == "Torrent 檔案"
    assert json.loads(json.dumps(result)) == result


def test_upload_rejects_missing_file_before_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(ValueError, match="does not exist"):
        client.upload_file_to_property(
            "page-1", tmp_path / "missing.torrent", property_name="Torrent 檔案"
        )

    opener.open.assert_not_called()


def test_upload_rejects_oversized_file_before_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    oversized = tmp_path / "huge.torrent"
    with oversized.open("wb") as handle:
        handle.truncate(MAX_FILE_UPLOAD_BYTES + 1)
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(ValueError, match="exceeds"):
        client.upload_file_to_property("page-1", oversized, property_name="Torrent 檔案")

    opener.open.assert_not_called()


def test_send_file_upload_rejects_oversized_file_before_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    oversized = tmp_path / "huge.torrent"
    with oversized.open("wb") as handle:
        handle.truncate(MAX_FILE_UPLOAD_BYTES + 1)
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(ValueError, match="exceeds"):
        client.send_file_upload("upload-1", oversized)

    opener.open.assert_not_called()


def test_check_upload_file_requires_torrent_suffix(tmp_path: Path) -> None:
    wrong = tmp_path / "release.mkv"
    wrong.write_bytes(b"x")

    with pytest.raises(ValueError, match=r"\.torrent"):
        check_upload_file(wrong, required_suffix=".torrent")


def test_check_upload_file_rejects_long_attachment_name(tmp_path: Path) -> None:
    path = tmp_path / "release.torrent"
    path.write_bytes(b"x")

    with pytest.raises(ValueError, match="100 characters"):
        check_upload_file(path, filename="x" * 101)


def test_attach_file_to_page_rejects_long_attachment_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(ValueError, match="100 characters"):
        client.attach_file_to_page(
            "page-1",
            "upload-1",
            filename="x" * 101,
            property_name="Torrent 檔案",
        )

    opener.open.assert_not_called()


def test_rich_text_splits_items_at_2000_characters() -> None:
    text = "a" * 2000 + "b" * 2000 + "c"

    items = rich_text(text)["rich_text"]

    assert [len(item["text"]["content"]) for item in items] == [2000, 2000, 1]
    assert "".join(item["text"]["content"] for item in items) == text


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

    page = client.create_page("source-1", {"狀態": status("Downloading")})

    request = opener.open.call_args.args[0]
    assert request.full_url == "https://api.notion.com/v1/pages"
    assert request.get_method() == "POST"
    payload = json.loads(request.data)
    assert payload["parent"] == {"type": "data_source_id", "data_source_id": "source-1"}
    assert payload["properties"]["狀態"]["status"]["name"] == "Downloading"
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


def test_create_file_upload_post_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [_http_error_notion(500, b"boom")]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    with pytest.raises(NotionError, match="HTTP 500"):
        client.create_file_upload(filename="r.torrent", content_type="application/x-bittorrent")

    assert opener.open.call_count == 1
    assert sleeps == []


def test_send_file_upload_post_is_not_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    torrent = tmp_path / "release.torrent"
    torrent.write_bytes(b"d8:announce0:e")
    client = NotionClient(NotionConfig("secret"))
    opener = Mock()
    opener.open.side_effect = [_http_error_notion(500, b"boom")]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    with pytest.raises(NotionError, match="HTTP 500"):
        client.send_file_upload("upload-1", torrent)

    assert opener.open.call_count == 1
    assert sleeps == []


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

    client.update_page_properties("page-1", {"狀態": status("Done")})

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

    client.update_page_properties("page-1", {"狀態": status("done")})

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
