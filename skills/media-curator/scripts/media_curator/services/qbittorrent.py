"""Minimal qBittorrent WebAPI client."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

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
    """Connection settings for qBittorrent."""

    base_url: str
    username: str | None = None
    password: str | None = None
    timeout: float = 30.0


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
        self._opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Referer": f"{self._base_url}/",
            "Origin": self._base_url,
        }
        if content_type is not None:
            headers["Content-Type"] = content_type
        return headers

    def _request(
        self,
        path: str,
        *,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        method: str | None = None,
    ) -> bytes:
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

    def login(self) -> None:
        """Authenticate and retain the session cookie."""
        payload = urlencode(
            {
                "username": self.config.username or "",
                "password": self.config.password or "",
            }
        ).encode("utf-8")
        response = self._request(
            "/api/v2/auth/login",
            data=payload,
            headers=self._headers("application/x-www-form-urlencoded"),
        )
        if response.strip() != b"Ok.":
            raise QBitError("qBittorrent login failed")

    def torrents(self, hashes: list[str] | None = None) -> list[TorrentStatus]:
        """List torrents, optionally filtered by hash."""
        path = "/api/v2/torrents/info"
        if hashes:
            path = f"{path}?{urlencode({'hashes': '|'.join(hashes)})}"
        value: Any = json.loads(self._request(path))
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
