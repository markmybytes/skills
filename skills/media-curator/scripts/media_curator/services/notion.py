"""Minimal Notion REST API client."""

from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, build_opener
from uuid import uuid4

from .http import HTTPStatusError, is_retryable_method, request_with_retry

MAX_FILE_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_ATTACHMENT_NAME_LENGTH = 100
RICH_TEXT_ITEM_LIMIT = 2000
TORRENT_CONTENT_TYPE = "application/x-bittorrent"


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
        retry: bool | None = None,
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
        should_retry = is_retryable_method(method) if retry is None else retry
        return self._send(request, retry=should_retry)

    def _request_multipart(
        self,
        path: str,
        *,
        filename: str,
        content: bytes,
        content_type: str,
        method: str = "POST",
    ) -> dict[str, Any]:
        """POST one multipart/form-data file part under the ``file`` field."""
        boundary = f"----media-curator-{uuid4().hex}"
        head = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
        request = Request(
            f"https://api.notion.com{path}",
            data=head + content + f"\r\n--{boundary}--\r\n".encode(),
            headers={
                "Authorization": f"Bearer {self.config.token}",
                "Notion-Version": self.config.api_version,
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
            },
            method=method,
        )
        return self._send(request, retry=False)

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
        """Create a page in a data source (POST, never retried)."""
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

    def create_file_upload(
        self,
        *,
        filename: str,
        content_type: str,
        mode: str = "single_part",
    ) -> dict[str, Any]:
        """Start a file upload; the response carries the ``id`` to send to."""
        return self._request(
            "/v1/file_uploads",
            method="POST",
            payload={"mode": mode, "filename": filename, "content_type": content_type},
        )

    def send_file_upload(
        self,
        file_upload_id: str,
        path: Path,
        *,
        content_type: str = TORRENT_CONTENT_TYPE,
    ) -> dict[str, Any]:
        """Send the bytes of ``path`` to an existing file upload."""
        check_upload_file(path)
        return self._request_multipart(
            f"/v1/file_uploads/{file_upload_id}/send",
            filename=path.name,
            content=path.read_bytes(),
            content_type=content_type,
        )

    def attach_file_to_page(
        self,
        page_id: str,
        file_upload_id: str,
        *,
        filename: str,
        property_name: str,
    ) -> dict[str, Any]:
        """Attach an uploaded file to a page ``files`` property."""
        check_attachment_name(filename)
        return self.update_page_properties(
            page_id,
            {
                property_name: {
                    "type": "files",
                    "files": [
                        {
                            "type": "file_upload",
                            "file_upload": {"id": file_upload_id},
                            "name": filename,
                        }
                    ],
                }
            },
        )

    def upload_file_to_property(
        self,
        page_id: str,
        path: Path,
        *,
        property_name: str,
        content_type: str = TORRENT_CONTENT_TYPE,
    ) -> dict[str, Any]:
        """Create, send and attach one file; returns a JSON-safe summary."""
        size = check_upload_file(path)
        upload = self.create_file_upload(filename=path.name, content_type=content_type)
        file_upload_id = upload.get("id")
        if not isinstance(file_upload_id, str):
            raise NotionError("Notion file upload response is missing an id")
        sent = self.send_file_upload(file_upload_id, path, content_type=content_type)
        self.attach_file_to_page(
            page_id,
            file_upload_id,
            filename=path.name,
            property_name=property_name,
        )
        return {
            "page_id": page_id,
            "property": property_name,
            "filename": path.name,
            "size": size,
            "file_upload_id": file_upload_id,
            "status": sent.get("status"),
        }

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
        # Every other POST (create, upload) stays non-retryable.
        return self._request(
            f"/v1/data_sources/{data_source_id}/query{query}",
            method="POST",
            payload=payload,
            retry=True,
        )


def _seconds_text(value: float) -> str:
    """Render a retry delay without a trailing .0 when integral."""
    return str(int(value)) if float(value).is_integer() else str(value)


def check_attachment_name(name: str) -> None:
    """Reject attachment names Notion will not accept."""
    if len(name) > MAX_ATTACHMENT_NAME_LENGTH:
        raise ValueError(f"Attachment name exceeds {MAX_ATTACHMENT_NAME_LENGTH} characters: {name}")


def check_upload_file(
    path: Path,
    *,
    required_suffix: str | None = None,
    filename: str | None = None,
) -> int:
    """Validate a file upload source before any request; return its size in bytes."""
    if not path.is_file():
        raise ValueError(f"File does not exist: {path}")
    if required_suffix is not None and path.suffix.lower() != required_suffix:
        raise ValueError(f"File must end with {required_suffix}: {path}")
    check_attachment_name(filename or path.name)
    size = path.stat().st_size
    if size > MAX_FILE_UPLOAD_BYTES:
        raise ValueError(f"File exceeds {MAX_FILE_UPLOAD_BYTES} bytes: {path} ({size} bytes)")
    return size


def rich_text_items(value: str) -> list[dict[str, Any]]:
    """Split ``value`` into rich-text items; Notion caps each text item at 2000 chars.

    shortcut: a 100-item rich-text array caps this at 200k chars, split across
    properties if longer context is ever needed.
    """
    chunks = [
        value[index : index + RICH_TEXT_ITEM_LIMIT]
        for index in range(0, len(value), RICH_TEXT_ITEM_LIMIT)
    ]
    return [{"text": {"content": chunk}} for chunk in chunks or [""]]


def rich_text(value: str) -> dict[str, Any]:
    """Build a Notion rich-text property value, chunked to the per-item cap."""
    return {"rich_text": rich_text_items(value)}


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
