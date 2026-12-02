"""Campaign state: the minimal JSON record a curation run carries between stages.

The schema is deliberately small. ``campaign_id``, ``stage`` and ``media_root``
are the only required keys; everything else is caller-managed metadata.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REQUIRED_KEYS = ("campaign_id", "stage", "media_root")


def _timestamp() -> str:
    """Current time as an ISO-8601 UTC string."""
    return datetime.now(UTC).isoformat()


def _normalize(data: dict[str, Any]) -> dict[str, Any]:
    """Validate required keys and fill missing timestamps in place."""
    missing = [key for key in REQUIRED_KEYS if not data.get(key)]
    if missing:
        raise ValueError(f"Campaign missing required keys: {', '.join(missing)}")
    now = _timestamp()
    data.setdefault("created_at", now)
    data.setdefault("updated_at", data["created_at"])
    return data


def load(path: Path) -> dict[str, Any]:
    """Read campaign state from ``path``.

    Raises:
        FileNotFoundError: If the campaign file does not exist.
        ValueError: If required keys are missing or JSON is invalid.
    """
    return _normalize(_read(path))


def _read(path: Path) -> dict[str, Any]:
    """Parse campaign JSON without requiring the mandatory keys."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid campaign JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Campaign file must contain a JSON object: {path}")
    return data


def save(path: Path, data: dict[str, Any]) -> None:
    """Write campaign state to ``path`` atomically."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = _normalize(dict(data))
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def update(path: Path, **fields: Any) -> dict[str, Any]:
    """Apply ``fields`` to the campaign at ``path`` and return the merged state."""
    data = load(path)
    data.update(fields)
    data["updated_at"] = _timestamp()
    save(path, data)
    return data


def _resolved_root(name: str, value: str | Path) -> str:
    """Resolve a root path, rejecting empty and non-absolute values."""
    raw = str(value).strip()
    if raw in ("", "."):
        raise ValueError(f"{name} must not be empty")
    resolved = Path(value).expanduser().resolve()
    if not resolved.is_absolute():
        raise ValueError(f"{name} must be an absolute path: {value}")
    return str(resolved)


def merge(
    path: Path,
    *,
    notion_page_id: str,
    qbit_hash: str,
    media_root: str | Path,
    staging_root: str | Path,
    library_root: str | Path,
    qbit_name: str | None = None,
    qbit_content_path: str | None = None,
    tmdb_id: int | None = None,
    campaign_id: str | None = None,
) -> dict[str, Any]:
    """Merge binding fields into the campaign at ``path`` without writing it.

    ``campaign_id`` is preserved when the campaign already has one, otherwise
    taken from ``campaign_id`` or generated. ``stage`` starts at ``download``
    and is never reset once present. Optional fields are only written when
    given.

    Raises:
        ValueError: If a root is empty or not absolute, or the campaign is
            already bound to a different ``notion_page_id`` or ``qbit_hash``;
            always before any write.
    """
    target = Path(path)
    data = _read(target) if target.exists() else {}
    for key, value in (("notion_page_id", notion_page_id), ("qbit_hash", qbit_hash)):
        existing = data.get(key)
        if existing and existing != value:
            raise ValueError(
                f"Campaign {target} is already bound to {key} {existing!r}, not {value!r}"
            )
    resolved = {
        "media_root": _resolved_root("media_root", media_root),
        "staging_root": _resolved_root("staging_root", staging_root),
        "library_root": _resolved_root("library_root", library_root),
    }
    existing_id = data.get("campaign_id")
    data.update(
        {
            "campaign_id": existing_id or campaign_id or str(uuid.uuid4()),
            "stage": data.get("stage") or "download",
            "notion_page_id": notion_page_id,
            "qbit_hash": qbit_hash,
            **resolved,
        }
    )
    optional = {
        "qbit_name": qbit_name,
        "qbit_content_path": qbit_content_path,
        "tmdb_id": tmdb_id,
    }
    data.update({key: value for key, value in optional.items() if value is not None})
    now = _timestamp()
    data.setdefault("created_at", now)
    data["updated_at"] = now
    return data


def bind(
    path: Path,
    *,
    notion_page_id: str,
    qbit_hash: str,
    media_root: str | Path,
    staging_root: str | Path,
    library_root: str | Path,
    qbit_name: str | None = None,
    qbit_content_path: str | None = None,
    tmdb_id: int | None = None,
    campaign_id: str | None = None,
) -> dict[str, Any]:
    """Bind a campaign to its sources and roots, then save and return it."""
    data = merge(
        path,
        notion_page_id=notion_page_id,
        qbit_hash=qbit_hash,
        media_root=media_root,
        staging_root=staging_root,
        library_root=library_root,
        qbit_name=qbit_name,
        qbit_content_path=qbit_content_path,
        tmdb_id=tmdb_id,
        campaign_id=campaign_id,
    )
    save(path, data)
    return data
