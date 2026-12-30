"""Minimal Notion REST API client."""

from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass
from typing import Any
from urllib.error import URLError
from urllib.request import Request, build_opener

from .http import HTTPStatusError, request_with_retry


class NotionError(RuntimeError):
    """Raised when Notion rejects a request."""

    def __init__(self, message: str, *, code: int | None = None, detail: str | None = None) -> None:
        self.code = code
        self.detail = detail
        super().__init__(message)


@dataclass(frozen=True)
class NotionConfig:
    """Connection settings for Notion."""

    token: str
    api_version: str = "2026-12-01"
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
        retry: bool = True,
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
        return self._send(request, retry=retry)

    def _send(self, request: Request, *, retry: bool = False) -> dict[str, Any]:
        try:
            response_body = request_with_retry(
                self._opener,
                request,
                timeout=self.config.timeout,
                retry=retry,
            )
        except HTTPStatusError as exc:
            suffix = ""
            if exc.retry_after is not None:
                suffix = f"; retry after {_seconds_text(exc.retry_after)}s"
            raise NotionError(
                f"Notion HTTP {exc.code}{suffix}: {exc.detail}",
                code=exc.code,
                detail=exc.detail,
            ) from exc
        except URLError as exc:
            raise NotionError(f"Notion connection failed: {exc.reason}") from exc
        except (TimeoutError, ConnectionResetError) as exc:
            raise NotionError(f"Notion connection failed: {exc}") from exc

        if not response_body:
            return {}
        value: Any = json.loads(response_body)
        if not isinstance(value, dict):
            raise NotionError("Notion returned a non-object response")
        return value

    def get_page(self, page_id: str) -> dict[str, Any]:
        """Retrieve a page."""
        return self._request(f"/v1/pages/{page_id}")

    def create_page(
        self,
        data_source_id: str,
        properties: dict[str, Any],
    ) -> dict[str, Any]:
        """Create a page in a data source."""
        return self._request(
            "/v1/pages",
            method="POST",
            payload={
                "parent": {"type": "data_source_id", "data_source_id": data_source_id},
                "properties": properties,
            },
        )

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
        property_names: list[str] | None = None,
    ) -> dict[str, Any]:
        """Query a Notion data source.

        Notion returns only the title property unless ``property_names`` lists
        the others. They travel as ``filter_properties`` query parameters.
        """
        query = ""
        if property_names:
            query = "?" + urllib.parse.urlencode(
                [("filter_properties", name) for name in property_names]
            )
        payload: dict[str, Any] = {"page_size": page_size}
        if filter_value is not None:
            payload["filter"] = filter_value
        if sorts is not None:
            payload["sorts"] = sorts
        if start_cursor is not None:
            payload["start_cursor"] = start_cursor
        # Notion queries use POST but are read-only, so this POST is safe to retry.
        return self._request(
            f"/v1/data_sources/{data_source_id}/query{query}",
            method="POST",
            payload=payload,
            retry=True,
        )


def _seconds_text(value: float) -> str:
    """Render a retry delay without a trailing .0 when integral."""
    return str(int(value)) if float(value).is_integer() else str(value)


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
