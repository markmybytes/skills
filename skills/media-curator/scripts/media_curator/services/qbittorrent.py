"""Minimal qBittorrent WebAPI client."""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

_LOGIN_PATH = "/api/v2/auth/login"
_APP_AUTH_MODES = ("auto", "none", "cookie", "bearer")

_COMPLETE_STATES = frozenset(
    {
        "uploading",
        "stalledUP",
        "forcedUP",
        "queuedUP",
        "pausedUP",
        "stoppedUP",
    }
)


class QBitError(RuntimeError):
    """Raised when qBittorrent rejects a request."""


@dataclass(frozen=True)
class QBitConfig:
    """Connection settings for qBittorrent and its optional auth proxy."""

    base_url: str
    timeout: float = 30.0
    proxy_user: str | None = None
    proxy_password: str | None = None
    app_auth: str = "auto"
    api_key: str | None = None
    username: str | None = None
    password: str | None = None

    def __post_init__(self) -> None:
        """Resolve the app auth mode and reject impossible combinations."""
        if bool(self.proxy_user) != bool(self.proxy_password):
            raise ValueError(
                "Proxy Basic auth requires both MC_QBIT_PROXY_USER and MC_QBIT_PROXY_PASSWORD"
            )
        mode = self.app_auth
        if mode not in _APP_AUTH_MODES:
            raise ValueError(
                f"Invalid MC_QBIT_AUTH {mode!r}; expected one of {', '.join(_APP_AUTH_MODES)}"
            )
        if mode == "auto":
            if self.api_key:
                mode = "bearer"
            elif self.username and self.password:
                mode = "cookie"
            else:
                mode = "none"
        if mode == "none":
            if self.api_key or self.username or self.password:
                raise ValueError(
                    "MC_QBIT_AUTH=none conflicts with MC_QBIT_API_KEY, MC_QBIT_USER "
                    "or MC_QBIT_PASSWORD"
                )
        elif mode == "bearer":
            if not self.api_key:
                raise ValueError("MC_QBIT_AUTH=bearer requires MC_QBIT_API_KEY")
        else:
            if not (self.username and self.password):
                raise ValueError("MC_QBIT_AUTH=cookie requires MC_QBIT_USER and MC_QBIT_PASSWORD")
        if self.proxy_user and mode == "bearer":
            raise ValueError(
                "Proxy Basic auth and qBittorrent Bearer auth cannot share the Authorization "
                "header; use cookie login behind the proxy, a separate API ingress, or a "
                "proxy API-key header"
            )
        object.__setattr__(self, "app_auth", mode)


@dataclass(frozen=True)
class TorrentStatus:
    """qBittorrent torrent state needed by the worker."""

    hash: str
    name: str
    state: str
    progress: float
    completion_on: int
    content_path: str
    size: int

    @property
    def is_complete(self) -> bool:
        """Return whether the torrent is safe to organize."""
        return self.progress >= 1 and self.completion_on > 0 and self.state in _COMPLETE_STATES

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TorrentStatus:
        """Build a status from qBittorrent JSON."""
        return cls(
            hash=str(value["hash"]),
            name=str(value["name"]),
            state=str(value["state"]),
            progress=float(value["progress"]),
            completion_on=int(value.get("completion_on", 0)),
            content_path=str(value.get("content_path", "")),
            size=int(value.get("size", 0)),
        )


class QBitClient:
    """Synchronous qBittorrent WebAPI client."""

    def __init__(self, config: QBitConfig) -> None:
        self.config = config
        self._base_url = config.base_url.rstrip("/")
        self._cookie_jar = CookieJar()
        self._opener = build_opener(HTTPCookieProcessor(self._cookie_jar))
        self._logged_in = False

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        """Build request headers, never emitting two Authorization schemes."""
        headers = {
            "Referer": f"{self._base_url}/",
            "Origin": self._base_url,
        }
        if self.config.proxy_user:
            credentials = f"{self.config.proxy_user}:{self.config.proxy_password}"
            token = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        elif self.config.app_auth == "bearer":
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        if content_type is not None:
            headers["Content-Type"] = content_type
        return headers

    def _login(self) -> None:
        """Log in with the cookie flow; the SID lands in the cookie jar."""
        body = urlencode(
            {"username": self.config.username, "password": self.config.password}
        ).encode("utf-8")
        response = self._request(
            _LOGIN_PATH,
            data=body,
            headers=self._headers("application/x-www-form-urlencoded"),
        )
        text = response.decode("utf-8", errors="replace").strip()
        if text not in ("", "Ok."):
            raise QBitError(f"qBittorrent login failed: {text or 'empty response'}")
        self._logged_in = True

    def _request(
        self,
        path: str,
        *,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        method: str | None = None,
    ) -> bytes:
        if self.config.app_auth == "cookie" and not self._logged_in and path != _LOGIN_PATH:
            self._login()
        request = Request(
            f"{self._base_url}{path}",
            data=data,
            headers=headers or self._headers(),
            method=method,
        )
        try:
            with self._opener.open(request, timeout=self.config.timeout) as response:
                body: bytes = response.read()
                return body
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise QBitError(f"qBittorrent HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise QBitError(f"qBittorrent connection failed: {exc.reason}") from exc

    def torrents(self, hashes: list[str] | None = None) -> list[TorrentStatus]:
        """List torrents, optionally filtered by hash."""
        path = "/api/v2/torrents/info"
        if hashes:
            path = f"{path}?{urlencode({'hashes': '|'.join(hashes)})}"
        body = self._request(path)
        try:
            value: Any = json.loads(body)
        except json.JSONDecodeError as exc:
            preview = body[:120].decode("utf-8", errors="replace")
            raise QBitError(
                f"qBittorrent returned a non-JSON response: {exc}; body starts with: {preview!r}"
            ) from exc
        if not isinstance(value, list):
            raise QBitError("qBittorrent returned an invalid torrent list")
        return [TorrentStatus.from_dict(item) for item in value if isinstance(item, dict)]

    def export_torrent(self, torrent_hash: str, destination: Path) -> None:
        """Download the .torrent file for a hash and write it to destination."""
        body = self._request(f"/api/v2/torrents/export?{urlencode({'hash': torrent_hash})}")
        if not body:
            raise QBitError(f"qBittorrent returned an empty torrent for {torrent_hash}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(body)

    def add_torrent(self, torrent_path: Path, *, save_path: str | None = None) -> None:
        """Upload and start a .torrent file."""
        if not torrent_path.is_file():
            raise FileNotFoundError(torrent_path)

        boundary = f"----media-curator-{uuid.uuid4().hex}"
        file_name = torrent_path.name.replace('"', "_").replace("\r", "_").replace("\n", "_")
        body = bytearray()
        if save_path is not None:
            body.extend(f"--{boundary}\r\n".encode())
            body.extend(b'Content-Disposition: form-data; name="savepath"\r\n\r\n')
            body.extend(save_path.encode("utf-8"))
            body.extend(b"\r\n")

        body.extend(f"--{boundary}\r\n".encode())
        body.extend(
            (
                f'Content-Disposition: form-data; name="torrents"; filename="{file_name}"\r\n'
            ).encode()
        )
        body.extend(b"Content-Type: application/x-bittorrent\r\n\r\n")
        body.extend(torrent_path.read_bytes())
        body.extend(f"\r\n--{boundary}--\r\n".encode())

        self._request(
            "/api/v2/torrents/add",
            data=bytes(body),
            headers=self._headers(f"multipart/form-data; boundary={boundary}"),
        )
