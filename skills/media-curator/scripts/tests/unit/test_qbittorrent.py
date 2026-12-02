"""Tests for the qBittorrent client."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import urlencode

import pytest

from media_curator.services.qbittorrent import QBitClient, QBitConfig, QBitError, TorrentStatus


class _Response(io.BytesIO):
    """Minimal response context manager."""


def _status(**overrides: object) -> TorrentStatus:
    value: dict[str, object] = {
        "hash": "abc",
        "name": "Release",
        "state": "uploading",
        "progress": 1.0,
        "completion_on": 123,
        "content_path": "/downloads/Release",
        "size": 456,
    }
    value.update(overrides)
    return TorrentStatus.from_dict(value)


def test_complete_uploading_torrent() -> None:
    assert _status().is_complete


@pytest.mark.parametrize(
    "state",
    ["uploading", "stalledUP", "forcedUP", "queuedUP", "pausedUP", "stoppedUP"],
)
def test_complete_states(state: str) -> None:
    assert _status(state=state).is_complete


@pytest.mark.parametrize(
    "overrides",
    [
        {"progress": 0.9},
        {"completion_on": 0},
        {"state": "moving"},
        {"state": "checkingResumeData"},
        {"state": "checkingUP"},
        {"state": "checkingDL"},
        {"state": "downloading"},
        {"state": "broken"},
        {"state": "error"},
        {"state": "missingFiles"},
        {"state": "unknown"},
    ],
)
def test_incomplete_torrent(overrides: dict[str, object]) -> None:
    assert not _status(**overrides).is_complete


def test_requests_use_bearer_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", "qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"[]")
    monkeypatch.setattr(client, "_opener", opener)

    client.torrents()

    request = opener.open.call_args.args[0]
    assert request.get_header("Authorization") == "Bearer qbt_test_key"
    assert request.get_header("Referer") == "http://localhost:8080/"
    assert request.get_header("Origin") == "http://localhost:8080"


@pytest.mark.parametrize("api_key", [None, ""])
def test_requests_without_api_key_omit_authorization(
    api_key: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key))
    opener = Mock()
    opener.open.return_value = _Response(b"[]")
    monkeypatch.setattr(client, "_opener", opener)

    client.torrents()

    request = opener.open.call_args.args[0]
    assert request.get_header("Authorization") is None
    assert request.get_header("Referer") == "http://localhost:8080/"
    assert request.get_header("Origin") == "http://localhost:8080"


def test_api_key_defaults_to_none() -> None:
    assert QBitConfig("http://localhost:8080").api_key is None


def test_torrents_non_json_response_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", "qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"<html>proxy page</html>")
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(QBitError) as exc_info:
        client.torrents()

    message = str(exc_info.value)
    assert "non-JSON" in message
    assert "<html>proxy page</html>" in message


def test_add_torrent_uploads_multipart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    torrent = tmp_path / "release.torrent"
    torrent.write_bytes(b"torrent-data")
    client = QBitClient(QBitConfig("http://localhost:8080", "qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"Ok.")
    monkeypatch.setattr(client, "_opener", opener)

    client.add_torrent(torrent, save_path="/downloads")

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith("/api/v2/torrents/add")
    assert b"torrent-data" in request.data
    assert b'name="savepath"' in request.data


def test_export_torrent_writes_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", "qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"d4:infod4:name4:teste")
    monkeypatch.setattr(client, "_opener", opener)

    destination = tmp_path / "nested" / "dir" / "release.torrent"
    client.export_torrent("abc123", destination)

    request = opener.open.call_args.args[0]
    assert request.full_url == "http://localhost:8080/api/v2/torrents/export?hash=abc123"
    assert destination.read_bytes() == b"d4:infod4:name4:teste"


def test_export_torrent_url_encodes_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", "qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"data")
    monkeypatch.setattr(client, "_opener", opener)

    torrent_hash = "ab/cd&ef g"
    client.export_torrent(torrent_hash, tmp_path / "release.torrent")

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith(f"/api/v2/torrents/export?{urlencode({'hash': torrent_hash})}")
    assert " " not in request.full_url


def test_export_torrent_rejects_empty_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", "qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"")
    monkeypatch.setattr(client, "_opener", opener)

    destination = tmp_path / "release.torrent"
    with pytest.raises(QBitError, match="empty"):
        client.export_torrent("abc123", destination)

    assert not destination.exists()
