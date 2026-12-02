"""Campaign state: the minimal JSON record a curation run carries between stages.

The schema is deliberately small. ``campaign_id``, ``stage`` and ``media_root``
are the only required keys; everything else is caller-managed metadata.
"""

from __future__ import annotations

import json
import os
import tempfile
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
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid campaign JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Campaign file must contain a JSON object: {path}")
    return _normalize(data)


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
