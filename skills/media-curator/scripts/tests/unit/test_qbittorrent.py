"""Tests for the qBittorrent client."""

from __future__ import annotations

import base64
import contextlib
import io
import threading
from collections.abc import Iterator
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import urlencode

import pytest

from media_curator.services.http import HTTPStatusError
from media_curator.services.qbittorrent import (
    QBitClient,
    QBitConfig,
    QBitError,
    TorrentStatus,
    selected_summary,
)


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


def test_torrent_status_save_path_defaults_empty() -> None:
    assert _status().save_path == ""


def test_torrent_status_reads_save_path() -> None:
    assert _status(save_path="/downloads").save_path == "/downloads"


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
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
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
    client = QBitClient(QBitConfig("http://localhost:8080", api_key=api_key))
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
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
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
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"Ok.")
    monkeypatch.setattr(client, "_opener", opener)

    client.add_torrent(torrent, save_path="/downloads")

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith("/api/v2/torrents/add")
    assert b"torrent-data" in request.data
    assert b'name="savepath"' in request.data


def test_export_torrent_writes_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"d4:infod4:name4:teste")
    monkeypatch.setattr(client, "_opener", opener)

    destination = tmp_path / "nested" / "dir" / "release.torrent"
    client.export_torrent("abc123", destination)

    request = opener.open.call_args.args[0]
    assert request.full_url == "http://localhost:8080/api/v2/torrents/export?hash=abc123"
    assert destination.read_bytes() == b"d4:infod4:name4:teste"


def test_export_torrent_url_encodes_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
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
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b"")
    monkeypatch.setattr(client, "_opener", opener)

    destination = tmp_path / "release.torrent"
    with pytest.raises(QBitError, match="empty"):
        client.export_torrent("abc123", destination)

    assert not destination.exists()


def test_config_auto_prefers_bearer() -> None:
    assert QBitConfig("http://localhost:8080", api_key="key").app_auth == "bearer"


def test_config_auto_prefers_cookie_over_none() -> None:
    config = QBitConfig("http://localhost:8080", username="admin", password="pw")
    assert config.app_auth == "cookie"


def test_config_auto_without_credentials_is_none() -> None:
    assert QBitConfig("http://localhost:8080").app_auth == "none"


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"app_auth": "none"}, "none"),
        ({"app_auth": "cookie", "username": "admin", "password": "pw"}, "cookie"),
        ({"app_auth": "bearer", "api_key": "key"}, "bearer"),
        ({"app_auth": "auto", "api_key": "key"}, "bearer"),
    ],
)
def test_config_explicit_modes(kwargs: dict[str, Any], expected: str) -> None:
    assert QBitConfig("http://localhost:8080", **kwargs).app_auth == expected


def test_config_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="Invalid MC_QBIT_AUTH"):
        QBitConfig("http://localhost:8080", app_auth="digest")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"app_auth": "bearer"},
        {"app_auth": "cookie"},
        {"app_auth": "cookie", "username": "admin"},
        {"app_auth": "cookie", "password": "pw"},
    ],
)
def test_config_explicit_mode_requires_credentials(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        QBitConfig("http://localhost:8080", **kwargs)


def test_config_none_rejects_credentials() -> None:
    with pytest.raises(ValueError, match="MC_QBIT_AUTH=none conflicts"):
        QBitConfig("http://localhost:8080", app_auth="none", api_key="key")


@pytest.mark.parametrize(
    "kwargs",
    [{"proxy_user": "edge"}, {"proxy_password": "pw"}],
)
def test_config_proxy_basic_requires_both_halves(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="MC_QBIT_PROXY_USER"):
        QBitConfig("http://localhost:8080", **kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"proxy_user": "edge", "proxy_password": "pw", "api_key": "key"},
        {"proxy_user": "edge", "proxy_password": "pw", "app_auth": "bearer", "api_key": "key"},
    ],
)
def test_config_refuses_proxy_basic_with_bearer(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="Authorization header"):
        QBitConfig("http://localhost:8080", **kwargs)


def test_config_allows_proxy_basic_with_cookie() -> None:
    config = QBitConfig(
        "http://localhost:8080",
        proxy_user="edge",
        proxy_password="pw",
        username="admin",
        password="s3cret",
    )
    assert config.app_auth == "cookie"


def test_headers_without_auth_carry_only_referer_and_origin() -> None:
    client = QBitClient(QBitConfig("http://localhost:8080"))
    assert client._headers() == {
        "Referer": "http://localhost:8080/",
        "Origin": "http://localhost:8080",
    }


def test_headers_bearer() -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="key"))
    assert client._headers()["Authorization"] == "Bearer key"


def test_headers_proxy_basic() -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", proxy_user="edge", proxy_password="pw"))
    expected = "Basic " + base64.b64encode(b"edge:pw").decode("ascii")
    assert client._headers()["Authorization"] == expected


def test_headers_proxy_cookie_never_sends_two_schemes() -> None:
    client = QBitClient(
        QBitConfig(
            "http://localhost:8080",
            proxy_user="edge",
            proxy_password="pw",
            username="admin",
            password="s3cret",
        )
    )
    headers = client._headers("application/x-www-form-urlencoded")
    assert headers["Authorization"].startswith("Basic ")
    assert "Bearer" not in headers["Authorization"]
    assert headers["Content-Type"] == "application/x-www-form-urlencoded"


@contextlib.contextmanager
def _fake_qbit(login_response: bytes = b"Ok.") -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """Serve a login endpoint plus torrents, recording every request."""
    calls: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            self._record("POST", self.rfile.read(length))
            self._respond(login_response, cookie="SID=abc123; Path=/")

        def do_GET(self) -> None:
            self._record("GET", b"")
            self._respond(b"[]")

        def _record(self, method: str, body: bytes) -> None:
            calls.append(
                {
                    "method": method,
                    "path": self.path,
                    "headers": {key.title(): value for key, value in self.headers.items()},
                    "body": body,
                }
            )

        def _respond(self, body: bytes, cookie: str | None = None) -> None:
            self.send_response(200)
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args: object) -> None:
            """Silence request logging."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_cookie_login_then_torrents_sends_sid_cookie() -> None:
    with _fake_qbit() as (base_url, calls):
        client = QBitClient(QBitConfig(base_url, username="admin", password="s3cret"))
        assert client.config.app_auth == "cookie"
        assert client.torrents() == []
        assert client.torrents() == []
        jar = [(cookie.name, cookie.value) for cookie in client._cookie_jar]

    assert [call["path"] for call in calls] == [
        "/api/v2/auth/login",
        "/api/v2/torrents/info",
        "/api/v2/torrents/info",
    ]
    login = calls[0]
    assert login["method"] == "POST"
    assert login["body"] == b"username=admin&password=s3cret"
    assert login["headers"]["Content-Type"] == "application/x-www-form-urlencoded"
    assert "Authorization" not in login["headers"]
    assert jar == [("SID", "abc123")]
    assert calls[1]["headers"]["Cookie"] == "SID=abc123"
    assert calls[2]["headers"]["Cookie"] == "SID=abc123"


def test_proxy_basic_with_cookie_login() -> None:
    with _fake_qbit() as (base_url, calls):
        client = QBitClient(
            QBitConfig(
                base_url,
                proxy_user="edge",
                proxy_password="pw",
                username="admin",
                password="s3cret",
            )
        )
        client.torrents()

    expected = "Basic " + base64.b64encode(b"edge:pw").decode("ascii")
    assert calls[0]["headers"]["Authorization"] == expected
    assert calls[1]["headers"]["Authorization"] == expected
    assert calls[1]["headers"]["Cookie"] == "SID=abc123"


def test_login_failure_is_reported() -> None:
    with _fake_qbit(login_response=b"Fails.") as (base_url, _calls):
        client = QBitClient(QBitConfig(base_url, username="admin", password="bad"))
        with pytest.raises(QBitError, match="login failed"):
            client.torrents()


def test_bearer_client_never_calls_login(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="key"))
    opener = Mock()
    opener.open.return_value = _Response(b"[]")
    monkeypatch.setattr(client, "_opener", opener)

    client.torrents()

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith("/api/v2/torrents/info")
    assert request.get_header("Authorization") == "Bearer key"


def _http_error(code: int, body: bytes = b"denied") -> HTTPError:
    headers = Message()
    return HTTPError(
        "http://localhost:8080/api/v2/torrents/info",
        code,
        "error",
        headers,
        io.BytesIO(body),
    )


def test_torrent_files_returns_per_file_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(
        b'[{"index":0,"path":"Show/E01.mkv","size":100,"priority":1,"progress":1},'
        b'{"index":1,"name":"Show/E02.mkv","size":200,"priority":0}]'
    )
    monkeypatch.setattr(client, "_opener", opener)

    files = client.torrent_files("abc123")

    request = opener.open.call_args.args[0]
    assert request.full_url.endswith("/api/v2/torrents/files?hash=abc123")
    assert request.get_method() == "GET"
    assert files == [
        {"index": 0, "path": "Show/E01.mkv", "size": 100, "priority": 1},
        {"index": 1, "path": "Show/E02.mkv", "size": 200, "priority": 0},
    ]


def test_torrent_files_rejects_non_list(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="qbt_test_key"))
    opener = Mock()
    opener.open.return_value = _Response(b'{"nope":true}')
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(QBitError, match="invalid file list"):
        client.torrent_files("abc123")


def test_selected_summary_counts_priority_zero_as_unselected() -> None:
    files = [
        {"index": 0, "path": "a", "size": 1, "priority": 1},
        {"index": 1, "path": "b", "size": 1, "priority": 0},
        {"index": 2, "path": "c", "size": 1, "priority": 6},
    ]

    assert selected_summary(files) == {"selected": 2, "total": 3}


def test_cookie_401_relogins_once_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", username="admin", password="pw"))
    opener = Mock()
    opener.open.side_effect = [
        _Response(b"Ok."),
        _http_error(401),
        _Response(b"Ok."),
        _Response(b"[]"),
    ]
    monkeypatch.setattr(client, "_opener", opener)

    assert client.torrents() == []
    assert opener.open.call_count == 4


def test_cookie_401_relogins_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", username="admin", password="pw"))
    opener = Mock()
    opener.open.side_effect = [
        _Response(b"Ok."),
        _http_error(401),
        _Response(b"Ok."),
        _http_error(401),
    ]
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(QBitError, match="HTTP 401") as exc_info:
        client.torrents()

    assert exc_info.value.code == 401
    assert opener.open.call_count == 4


@pytest.mark.parametrize(
    "config",
    [
        QBitConfig("http://localhost:8080", api_key="key"),
        QBitConfig("http://localhost:8080"),
    ],
)
@pytest.mark.parametrize("code", [401, 403])
def test_bearer_or_none_401_403_is_immediate_error(
    config: QBitConfig, code: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = QBitClient(config)
    opener = Mock()
    opener.open.side_effect = [_http_error(code)]
    monkeypatch.setattr(client, "_opener", opener)

    with pytest.raises(QBitError, match=f"HTTP {code}") as exc_info:
        client.torrents()

    assert exc_info.value.code == code
    assert opener.open.call_count == 1


def test_cookie_relogin_failure_surfaces_as_qbit_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", username="admin", password="pw"))
    client._logged_in = True
    opener = Mock()
    opener.open.side_effect = [_http_error(401)]
    monkeypatch.setattr(client, "_opener", opener)

    def _fail_login() -> None:
        raise HTTPStatusError(500, "login broken")

    monkeypatch.setattr(client, "_login", _fail_login)

    with pytest.raises(QBitError, match="HTTP 500") as exc_info:
        client.torrents()

    assert exc_info.value.code == 500


def test_get_5xx_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="key"))
    opener = Mock()
    opener.open.side_effect = [_http_error(503, b"busy"), _Response(b"[]")]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    assert client.torrents() == []
    assert opener.open.call_count == 2
    assert sleeps == [0.5]


def test_add_torrent_post_is_not_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    torrent = tmp_path / "release.torrent"
    torrent.write_bytes(b"d4:info")
    client = QBitClient(QBitConfig("http://localhost:8080", api_key="key"))
    opener = Mock()
    opener.open.side_effect = [_http_error(500, b"boom")]
    monkeypatch.setattr(client, "_opener", opener)
    sleeps: list[float] = []
    monkeypatch.setattr("media_curator.services.http.time.sleep", sleeps.append)

    with pytest.raises(QBitError, match="HTTP 500"):
        client.add_torrent(torrent)

    assert opener.open.call_count == 1
    assert sleeps == []
