"""Campaign state: the canonical JSON record a curation run carries between stages.

The schema is fixed: every campaign carries ``REQUIRED_KEYS``, gains
``OPTIONAL_KEYS`` as a run progresses, and has its timestamps managed here.
Unknown keys are rejected so a typo never silently lands in state. Legacy
``media_root``/``source`` files are migrated to ``campaign_root`` and
``agent_content_path`` on load; nothing else is aliased.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

REQUIRED_KEYS = (
    "campaign_id",
    "stage",
    "campaign_root",
    "staging_root",
    "library_root",
    "notion_page_id",
    "qbit_hash",
)
OPTIONAL_KEYS = (
    "qbit_name",
    "qbit_content_path",
    "agent_content_path",
    "tmdb_id",
    "media_type",
    "folder_name",
    "episode_map_path",
    "organize_output_root",
    "candidate_root",
    "destination_root",
    "target_root",
    "verify_status",
    "nfo_status",
    "subtitle_status",
    "blockers",
)
STAGE_RANKS = {"download": 0, "stage": 1, "organize": 2, "verify": 3, "done": 4}

_TIMESTAMP_KEYS = ("created_at", "updated_at")
_ALIASES = (("media_root", "campaign_root"), ("source", "agent_content_path"))


def _timestamp() -> str:
    """Current time as an ISO-8601 UTC string."""
    return datetime.now(UTC).isoformat()


def _migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Rename legacy keys to their canonical name, in place."""
    for old, new in _ALIASES:
        if old in data:
            data.setdefault(new, data.pop(old))
    return data


def _normalize(data: dict[str, Any]) -> dict[str, Any]:
    """Migrate, validate and fill timestamps in place."""
    _migrate(data)
    missing = [key for key in REQUIRED_KEYS if not data.get(key)]
    if missing:
        raise ValueError(f"Campaign missing required keys: {', '.join(missing)}")
    allowed = set(REQUIRED_KEYS) | set(OPTIONAL_KEYS) | set(_TIMESTAMP_KEYS)
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"Campaign has unknown keys: {', '.join(unknown)}")
    if data["stage"] not in STAGE_RANKS:
        raise ValueError(f"Unknown campaign stage: {data['stage']!r}")
    now = _timestamp()
    data.setdefault("created_at", now)
    data.setdefault("updated_at", data["created_at"])
    return data


def load(path: Path) -> dict[str, Any]:
    """Read campaign state from ``path``.

    Raises:
        FileNotFoundError: If the campaign file does not exist.
        ValueError: If keys are missing or unknown, the stage is unknown or the
            JSON is invalid.
    """
    return _normalize(_read(path))


def _read(path: Path) -> dict[str, Any]:
    """Parse campaign JSON without validating the schema."""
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
    """Apply ``fields`` to the campaign at ``path`` and return the merged state.

    Only ``stage`` and the optional mutable keys are accepted: roots bound at
    ``bind`` time and unknown keys are rejected so state cannot drift. A stage
    update may never move backwards.

    Raises:
        ValueError: If a key is unknown, or the stage is unknown or earlier than
            the current stage; always before any write.
    """
    unknown = sorted(key for key in fields if key != "stage" and key not in OPTIONAL_KEYS)
    if unknown:
        raise ValueError(f"Cannot update campaign keys: {', '.join(unknown)}")
    data = load(path)
    if "stage" in fields:
        _require_forward_stage(data["stage"], fields["stage"])
    data.update(fields)
    data["updated_at"] = _timestamp()
    save(path, data)
    return data


def _require_forward_stage(current: str, target: str) -> None:
    """Reject an unknown stage or one earlier than ``current``."""
    if target not in STAGE_RANKS:
        raise ValueError(f"Unknown campaign stage: {target!r}")
    if STAGE_RANKS[target] < STAGE_RANKS[current]:
        raise ValueError(f"Campaign stage may not regress: {current} -> {target}")


def set_stage(path: Path, stage: str) -> dict[str, Any]:
    """Advance the campaign at ``path`` to ``stage``; never moves backwards."""
    data = load(path)
    if stage not in STAGE_RANKS:
        raise ValueError(f"Unknown campaign stage: {stage!r}")
    if STAGE_RANKS[stage] <= STAGE_RANKS[data["stage"]]:
        return data
    return update(path, stage=stage)


def ensure_root(state: dict[str, Any], key: str, value: str | Path) -> str:
    """Return ``value`` resolved, raising when the campaign is bound elsewhere.

    Raises:
        ValueError: If ``value`` is empty or not absolute, or differs from the
            root the campaign was bound to.
    """
    supplied = _resolved_root(key, value)
    bound = state.get(key)
    if bound != supplied:
        raise ValueError(f"Campaign {key} {bound!r} does not match supplied {supplied!r}")
    return supplied


def deterministic_id(qbit_hash: str) -> str:
    """Stable campaign id derived from a qBittorrent info hash."""
    return qbit_hash[:12]


def _resolved_root(name: str, value: str | Path) -> str:
    """Resolve a root path, rejecting empty and non-absolute values."""
    raw = str(value).strip()
    if raw in ("", "."):
        raise ValueError(f"{name} must not be empty")
    resolved = Path(value).expanduser().resolve()
    if not resolved.is_absolute():
        raise ValueError(f"{name} must be an absolute path: {value}")
    return str(resolved)


def _absolute_path_string(name: str, value: str) -> str:
    """Validate an absolute path string without requiring it to exist."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be an absolute path string")
    if not (Path(value).is_absolute() or PurePosixPath(value).is_absolute()):
        raise ValueError(f"{name} must be an absolute path string: {value}")
    return value


def merge(
    path: Path,
    *,
    notion_page_id: str,
    qbit_hash: str,
    campaign_root: str | Path,
    staging_root: str | Path,
    library_root: str | Path,
    qbit_name: str | None = None,
    qbit_content_path: str | None = None,
    agent_content_path: str | None = None,
    tmdb_id: int | None = None,
    campaign_id: str | None = None,
) -> dict[str, Any]:
    """Merge binding fields into the campaign at ``path`` without writing it.

    ``campaign_id`` is preserved when the campaign already has one, otherwise
    taken from ``campaign_id`` or generated. ``stage`` starts at ``download``
    and is never reset once present. Optional fields are only written when
    given; content paths are validated as absolute path strings but need not
    exist yet.

    Raises:
        ValueError: If a root is empty or not absolute, a content path is not an
            absolute string, or the campaign is already bound to a different
            ``notion_page_id`` or ``qbit_hash``; always before any write.
    """
    target = Path(path)
    data = _migrate(_read(target)) if target.exists() else {}
    for key, value in (("notion_page_id", notion_page_id), ("qbit_hash", qbit_hash)):
        existing = data.get(key)
        if existing and existing != value:
            raise ValueError(
                f"Campaign {target} is already bound to {key} {existing!r}, not {value!r}"
            )
    resolved = {
        "campaign_root": _resolved_root("campaign_root", campaign_root),
        "staging_root": _resolved_root("staging_root", staging_root),
        "library_root": _resolved_root("library_root", library_root),
    }
    optional: dict[str, Any] = {"qbit_name": qbit_name, "tmdb_id": tmdb_id}
    for path_key, path_value in (
        ("qbit_content_path", qbit_content_path),
        ("agent_content_path", agent_content_path),
    ):
        if path_value is not None:
            optional[path_key] = _absolute_path_string(path_key, path_value)
    existing_id = data.get("campaign_id")
    data.update(
        {
            "campaign_id": existing_id or campaign_id or deterministic_id(qbit_hash),
            "stage": data.get("stage") or "download",
            "notion_page_id": notion_page_id,
            "qbit_hash": qbit_hash,
            **resolved,
        }
    )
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
    campaign_root: str | Path,
    staging_root: str | Path,
    library_root: str | Path,
    qbit_name: str | None = None,
    qbit_content_path: str | None = None,
    agent_content_path: str | None = None,
    tmdb_id: int | None = None,
    campaign_id: str | None = None,
) -> dict[str, Any]:
    """Bind a campaign to its sources and roots, then save and return it."""
    data = merge(
        path,
        notion_page_id=notion_page_id,
        qbit_hash=qbit_hash,
        campaign_root=campaign_root,
        staging_root=staging_root,
        library_root=library_root,
        qbit_name=qbit_name,
        qbit_content_path=qbit_content_path,
        agent_content_path=agent_content_path,
        tmdb_id=tmdb_id,
        campaign_id=campaign_id,
    )
    save(path, data)
    return data
