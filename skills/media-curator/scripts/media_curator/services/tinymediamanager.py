"""Minimal tinyMediaManager HTTP API client."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener


class TMMError(RuntimeError):
    """Raised when tinyMediaManager rejects a request."""


@dataclass(frozen=True)
class TMMConfig:
    """Connection settings for tinyMediaManager."""

    base_url: str
    api_key: str
    timeout: float = 30.0


@dataclass(frozen=True)
class TMMStatus:
    """tinyMediaManager system status."""

    version: str
    state: str
    busy: bool
    queued_main_tasks: int

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TMMStatus:
        """Build a status from the system endpoint response."""
        data = value.get("data")
        if not isinstance(data, dict):
            raise TMMError("tinyMediaManager returned no status data")
        return cls(
            version=str(data.get("version", "")),
            state=str(data.get("state", "")),
            busy=bool(data.get("busy", False)),
            queued_main_tasks=int(data.get("queuedMainTasks", 0)),
        )


class TMMClient:
    """Synchronous tinyMediaManager API client."""

    def __init__(self, config: TMMConfig) -> None:
        self.config = config
        self._base_url = config.base_url.rstrip("/")
        self._opener = build_opener()

    def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        payload: object | None = None,
    ) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self._base_url}{path}",
            data=body,
            headers={
                "api-key": self.config.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method=method,
        )
        try:
            with self._opener.open(request, timeout=self.config.timeout) as response:
                response_body: bytes = response.read()
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise TMMError(f"tinyMediaManager HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise TMMError(f"tinyMediaManager connection failed: {exc.reason}") from exc

        if not response_body:
            return {}
        value: Any = json.loads(response_body)
        if not isinstance(value, dict):
            raise TMMError("tinyMediaManager returned a non-object response")
        return value

    def status(self) -> TMMStatus:
        """Query tinyMediaManager system status."""
        return TMMStatus.from_dict(self._request("/api/system"))

    def commands(self, module: str, commands: list[dict[str, Any]]) -> dict[str, Any]:
        """Queue commands for one tinyMediaManager module."""
        if module not in {"movie", "tvshow", "movieset", "system"}:
            raise ValueError(f"Unsupported tinyMediaManager module: {module}")
        return self._request(f"/api/{module}", method="POST", payload=commands)

    def update_and_scrape_tv(self, show_path: str) -> dict[str, Any]:
        """Import a TV show and scrape newly discovered entries."""
        return self.commands(
            "tvshow",
            [
                {"action": "update", "scope": {"name": "show", "args": [show_path]}},
                {"action": "scrape", "scope": {"name": "new"}},
            ],
        )

    def read_nfo_tv(self, show_path: str) -> dict[str, Any]:
        """Restore explicit episode numbers after scraping."""
        return self.commands(
            "tvshow",
            [{"action": "readNfo", "scope": {"name": "path", "args": [show_path]}}],
        )

    def rename_and_write_nfo_tv(self, show_path: str) -> dict[str, Any]:
        """Rename using restored numbers and persist final NFOs."""
        return self.commands(
            "tvshow",
            [
                {"action": "rename", "scope": {"name": "path", "args": [show_path]}},
                {"action": "writeNfo", "scope": {"name": "path", "args": [show_path]}},
            ],
        )

    def run_tv_sequence(self, show_path: str) -> list[dict[str, Any]]:
        """Run the canonical mapping-safe TV sequence.

        Separate requests are required because tinyMediaManager reorders
        readNfo ahead of scrape inside a single request.
        """
        return [
            self.update_and_scrape_tv(show_path),
            self.read_nfo_tv(show_path),
            self.rename_and_write_nfo_tv(show_path),
        ]
