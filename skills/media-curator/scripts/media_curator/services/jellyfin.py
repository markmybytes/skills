"""Minimal Jellyfin API client."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener


class JellyfinError(RuntimeError):
    """Raised when Jellyfin rejects a request."""


@dataclass(frozen=True)
class JellyfinConfig:
    """Connection settings for Jellyfin."""

    base_url: str
    api_key: str
    user_id: str | None = None
    timeout: float = 30.0


@dataclass(frozen=True)
class JellyfinItem:
    """Jellyfin item fields used for verification."""

    id: str
    name: str
    item_type: str
    path: str | None
    season: int | None
    episode: int | None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> JellyfinItem:
        """Build an item from Jellyfin JSON."""
        season = value.get("ParentIndexNumber")
        episode = value.get("IndexNumber")
        return cls(
            id=str(value["Id"]),
            name=str(value.get("Name", "")),
            item_type=str(value.get("Type", "")),
            path=str(value["Path"]) if value.get("Path") is not None else None,
            season=int(season) if type(season) is int else None,
            episode=int(episode) if type(episode) is int else None,
        )


class JellyfinClient:
    """Synchronous Jellyfin API client."""

    def __init__(self, config: JellyfinConfig) -> None:
        self.config = config
        self._base_url = config.base_url.rstrip("/")
        self._opener = build_opener()

    def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        params: dict[str, str | int | bool] | None = None,
    ) -> bytes:
        url = f"{self._base_url}{path}"
        if params:
            url = f"{url}?{urlencode(params)}"
        request = Request(
            url,
            headers={
                "X-Emby-Token": self.config.api_key,
                "Accept": "application/json",
            },
            method=method,
        )
        try:
            with self._opener.open(request, timeout=self.config.timeout) as response:
                body: bytes = response.read()
                return body
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise JellyfinError(f"Jellyfin HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise JellyfinError(f"Jellyfin connection failed: {exc.reason}") from exc

    def refresh_library(self) -> None:
        """Start a Jellyfin library metadata refresh."""
        self._request("/Library/Refresh", method="POST")

    def items(
        self,
        *,
        item_type: str | None = None,
        recursive: bool = True,
        fields: list[str] | None = None,
    ) -> list[JellyfinItem]:
        """Query library items."""
        params: dict[str, str | int | bool] = {
            "Recursive": str(recursive).lower(),
        }
        if self.config.user_id is not None:
            params["UserId"] = self.config.user_id
        if item_type is not None:
            params["IncludeItemTypes"] = item_type
        if fields:
            params["Fields"] = ",".join(fields)

        value: Any = json.loads(self._request("/Items", params=params))
        if not isinstance(value, dict) or not isinstance(value.get("Items"), list):
            raise JellyfinError("Jellyfin returned an invalid item list")
        return [JellyfinItem.from_dict(item) for item in value["Items"] if isinstance(item, dict)]

    def episodes(self) -> list[JellyfinItem]:
        """Query episode items with verification fields."""
        return self.items(
            item_type="Episode",
            fields=["Path", "ParentIndexNumber", "IndexNumber"],
        )
