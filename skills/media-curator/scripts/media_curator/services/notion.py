"""Minimal Notion REST API client."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener


class NotionError(RuntimeError):
    """Raised when Notion rejects a request."""


@dataclass(frozen=True)
class NotionConfig:
    """Connection settings for Notion."""

    token: str
    api_version: str = "2026-03-11"
    timeout: float = 30.0


class NotionClient:
    """Synchronous Notion REST client."""

    def __init__(self, config: NotionConfig) -> None:
        self.config = config
        self._opener = build_opener()

    def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"https://api.notion.com{path}",
            data=body,
            headers={
                "Authorization": f"Bearer {self.config.token}",
                "Notion-Version": self.config.api_version,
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
            retry_after = exc.headers.get("Retry-After")
            suffix = f"; retry after {retry_after}s" if retry_after else ""
            raise NotionError(f"Notion HTTP {exc.code}{suffix}: {detail}") from exc
        except URLError as exc:
            raise NotionError(f"Notion connection failed: {exc.reason}") from exc

        if not response_body:
            return {}
        value: Any = json.loads(response_body)
        if not isinstance(value, dict):
            raise NotionError("Notion returned a non-object response")
        return value

    def get_page(self, page_id: str) -> dict[str, Any]:
        """Retrieve a page."""
        return self._request(f"/v1/pages/{page_id}")

    def update_page_properties(
        self,
        page_id: str,
        properties: dict[str, Any],
    ) -> dict[str, Any]:
        """Update only the supplied page properties."""
        return self._request(
            f"/v1/pages/{page_id}",
            method="PATCH",
            payload={"properties": properties},
        )

    def query_data_source(
        self,
        data_source_id: str,
        *,
        filter_value: dict[str, Any] | None = None,
        sorts: list[dict[str, str]] | None = None,
        start_cursor: str | None = None,
        page_size: int = 100,
    ) -> dict[str, Any]:
        """Query a Notion data source."""
        payload: dict[str, Any] = {"page_size": page_size}
        if filter_value is not None:
            payload["filter"] = filter_value
        if sorts is not None:
            payload["sorts"] = sorts
        if start_cursor is not None:
            payload["start_cursor"] = start_cursor
        return self._request(
            f"/v1/data_sources/{data_source_id}/query",
            method="POST",
            payload=payload,
        )


def rich_text(value: str) -> dict[str, Any]:
    """Build a Notion rich-text property value."""
    return {"rich_text": [{"text": {"content": value}}]}


def number(value: int | float) -> dict[str, Any]:
    """Build a Notion number property value."""
    return {"number": value}


def select(name: str) -> dict[str, Any]:
    """Build a Notion select property value."""
    return {"select": {"name": name}}


def status(name: str) -> dict[str, Any]:
    """Build a Notion status property value."""
    return {"status": {"name": name}}


def url(value: str) -> dict[str, Any]:
    """Build a Notion URL property value."""
    return {"url": value}
