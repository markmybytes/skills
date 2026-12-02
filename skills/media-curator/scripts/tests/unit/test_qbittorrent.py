"""Tests for the qBittorrent client."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import Mock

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
    return TorrentStatus.from_dict(value)  # type: ignore[arg-type]


def test_complete_uploading_torrent() -> None:
    assert _status().is_complete


@pytest.mark.parametrize(
    "overrides",
    [
        {"progress": 0.9},
        {"completion_on": 0},
        {"state": "moving"},
        {"state": "checkingResumeData"},
    ],
)
def test_incomplete_torrent(overrides: dict[str, object]) -> None:
    assert not _status(**overrides).is_complete


def test_login_sets_expected_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", "user", "pass"))
    opener = Mock()
    opener.open.return_value = _Response(b"Ok.")
    monkeypatch.setattr(client, "_opener", opener)

    client.login()

    request = opener.open.call_args.args[0]
    assert request.full_url == "http://localhost:8080/api/v2/auth/login"
    assert request.get_header("Referer") == "http://localhost:8080/"
    assert request.get_header("Origin") == "http://localhost:8080"


def test_login_rejects_bad_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", "user", "wrong"))
    opener = Mock()
    opener.open.return_value = _Response(b"Fails.")
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(QBitError, match="login failed"):
        client.login()


def test_add_torrent_uploads_multipart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    torrent = tmp_path / "release.torrent"
    torrent.write_bytes(b"torrent-data")
    client = QBitClient(QBitConfig("http://localhost:8080"))
    opener = Mock()
    opener.open.return_value = _Response(b"Ok.")
    monkeypatch.setattr(client, "_opener", opener)

    client.add_torrent(torrent, save_path="/downloads")

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith("/api/v2/torrents/add")
    assert b"torrent-data" in request.data
    assert b'name="savepath"' in request.data
