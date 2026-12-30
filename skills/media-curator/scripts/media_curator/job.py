"""Job state: the canonical JSON record a curation run carries between stages.

The schema is fixed: every job carries ``REQUIRED_KEYS``, gains
``OPTIONAL_KEYS`` as a run progresses, and has its timestamps managed here.
Unknown keys are rejected so a typo never silently lands in state. Legacy
``media_root``/``source`` files are migrated to ``runtime_root`` and
``source_path`` on load; nothing else is aliased.
"""

from __future__ import annotations

import json
import os
import socket
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

REQUIRED_KEYS = (
    "job_id",
    "stage",
    "runtime_root",
    "staging_root",
    "library_root",
    "notion_page_id",
    "qbit_hash",
)
OPTIONAL_KEYS = (
    "qbit_name",
    "source_path",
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
    "history",
    "last_host",
    "last_op_ts",
)
HISTORY_LIMIT = 50
STAGE_RANKS = {"download": 0, "stage": 1, "organize": 2, "verify": 3, "done": 4}
HOST_FRESH_WINDOW = timedelta(minutes=30)

_TIMESTAMP_KEYS = ("created_at", "updated_at")
_ALIASES = (("media_root", "runtime_root"), ("source", "source_path"))


def _now() -> datetime:
    """Current UTC time; patched in tests."""
    return datetime.now(UTC)


def _hostname() -> str:
    """This host's name; patched in tests."""
    return socket.gethostname()


def _timestamp() -> str:
    """Current time as an ISO-8601 UTC string."""
    return _now().isoformat()


def jobs_dir(runtime_root: str | Path) -> Path:
    """Directory holding flat ``<job_id>.json`` job files."""
    return Path(runtime_root) / ".media-curator" / "jobs"


def job_path(runtime_root: str | Path, job_id: str) -> Path:
    """Flat job file path for ``job_id`` under ``runtime_root``."""
    return jobs_dir(runtime_root) / f"{job_id}.json"


def staging_dir(runtime_root: str | Path, job_id: str) -> Path:
    """Derived default staging folder for ``job_id``."""
    return Path(runtime_root) / ".media-curator" / "staging" / job_id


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
        raise ValueError(f"Job missing required keys: {', '.join(missing)}")
    allowed = set(REQUIRED_KEYS) | set(OPTIONAL_KEYS) | set(_TIMESTAMP_KEYS)
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"Job has unknown keys: {', '.join(unknown)}")
    if data["stage"] not in STAGE_RANKS:
        raise ValueError(f"Unknown job stage: {data['stage']!r}")
    now = _timestamp()
    data.setdefault("created_at", now)
    data.setdefault("updated_at", data["created_at"])
    return data


def load(path: Path) -> dict[str, Any]:
    """Read job state from ``path``.

    Raises:
        FileNotFoundError: If the job file does not exist.
        ValueError: If keys are missing or unknown, the stage is unknown or the
            JSON is invalid.
    """
    return _normalize(_read(path))


def _read(path: Path) -> dict[str, Any]:
    """Parse job JSON without validating the schema."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid job JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Job file must contain a JSON object: {path}")
    return data


def save(path: Path, data: dict[str, Any]) -> None:
    """Write job state to ``path`` atomically."""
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
        for attempt in range(5):
            try:
                os.replace(tmp_name, target)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def update(path: Path, **fields: Any) -> dict[str, Any]:
    """Apply ``fields`` to the job at ``path`` and return the merged state.

    Only ``stage`` and the optional mutable keys are accepted: roots bound at
    ``bind`` time and unknown keys are rejected so state cannot drift. A stage
    update may never move backwards.

    Raises:
        ValueError: If a key is unknown, or the stage is unknown or earlier than
            the current stage; always before any write.
    """
    unknown = sorted(key for key in fields if key != "stage" and key not in OPTIONAL_KEYS)
    if unknown:
        raise ValueError(f"Cannot update job keys: {', '.join(unknown)}")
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
        raise ValueError(f"Unknown job stage: {target!r}")
    if STAGE_RANKS[target] < STAGE_RANKS[current]:
        raise ValueError(f"Job stage may not regress: {current} -> {target}")


def append_history(path: Path, *, task: str, detail: str, outcome: str) -> None:
    """Append one history entry to the job at ``path``, keeping the newest 50."""
    data = load(path)
    raw_history = data.get("history")
    history = list(raw_history) if isinstance(raw_history, list) else []
    history.append({"task": task, "detail": detail, "outcome": outcome, "ts": _timestamp()})
    data["history"] = history[-HISTORY_LIMIT:]
    save(path, data)


def stamp_host(path: Path) -> dict[str, Any]:
    """Record the current host and operation timestamp on the job at ``path``."""
    return update(path, last_host=_hostname(), last_op_ts=_timestamp())


def guard_host(path: Path) -> dict[str, Any]:
    """Load the job and refuse when another host mutated it within 30 minutes.

    Raises:
        ValueError: If ``last_host`` names another host and ``last_op_ts`` is
            within ``HOST_FRESH_WINDOW`` of now. The message names both hosts
            and the recorded timestamp.
    """
    data = load(path)
    last_host = data.get("last_host")
    current = _hostname()
    if not isinstance(last_host, str) or not last_host or last_host == current:
        return data
    last_op_ts = data.get("last_op_ts")
    if not isinstance(last_op_ts, str):
        return data
    try:
        parsed = datetime.fromisoformat(last_op_ts)
    except ValueError:
        return data
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    if _now() - parsed <= HOST_FRESH_WINDOW:
        raise ValueError(
            f"Job {path} was last mutated by host {last_host} at {last_op_ts}; "
            f"this host is {current} and the mutation is within 30 minutes — refusing to proceed"
        )
    return data


def set_stage(path: Path, stage: str) -> dict[str, Any]:
    """Advance the job at ``path`` to ``stage``; never moves backwards."""
    data = load(path)
    if stage not in STAGE_RANKS:
        raise ValueError(f"Unknown job stage: {stage!r}")
    if STAGE_RANKS[stage] <= STAGE_RANKS[data["stage"]]:
        return data
    return update(path, stage=stage)


def ensure_root(state: dict[str, Any], key: str, value: str | Path) -> str:
    """Return ``value`` resolved, raising when the job is bound elsewhere.

    Raises:
        ValueError: If ``value`` is empty or not absolute, or differs from the
            root the job was bound to.
    """
    supplied = _resolved_root(key, value)
    bound = state.get(key)
    if bound != supplied:
        raise ValueError(f"Job {key} {bound!r} does not match supplied {supplied!r}")
    return supplied


def deterministic_id(qbit_hash: str) -> str:
    """Stable job id derived from a qBittorrent info hash."""
    return qbit_hash[:12]


def job_id_for(qbit_hash: str, suffix: str | None = None) -> str:
    """Job id from a qBittorrent hash, plus ``-suffix`` when given."""
    base_id = deterministic_id(qbit_hash)
    return f"{base_id}-{suffix}" if suffix else base_id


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
    runtime_root: str | Path,
    staging_root: str | Path,
    library_root: str | Path,
    qbit_name: str | None = None,
    source_path: str | None = None,
    tmdb_id: int | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Merge binding fields into the job at ``path`` without writing it.

    ``job_id`` is preserved when the job already has one, otherwise
    taken from ``job_id`` or generated. ``stage`` starts at ``download``
    and is never reset once present. Optional fields are only written when
    given; path values are validated as absolute path strings but need not
    exist yet.

    Raises:
        ValueError: If a root is empty or not absolute, a path value is not an
            absolute string, or the job is already bound to a different
            ``notion_page_id`` or ``qbit_hash``; always before any write.
    """
    target = Path(path)
    data = _migrate(_read(target)) if target.exists() else {}
    for key, value in (("notion_page_id", notion_page_id), ("qbit_hash", qbit_hash)):
        existing = data.get(key)
        if existing and existing != value:
            raise ValueError(f"Job {target} is already bound to {key} {existing!r}, not {value!r}")
    resolved = {
        "runtime_root": _resolved_root("runtime_root", runtime_root),
        "staging_root": _resolved_root("staging_root", staging_root),
        "library_root": _resolved_root("library_root", library_root),
    }
    optional: dict[str, Any] = {"qbit_name": qbit_name, "tmdb_id": tmdb_id}
    if source_path is not None:
        optional["source_path"] = _absolute_path_string("source_path", source_path)
    existing_id = data.get("job_id")
    data.update(
        {
            "job_id": existing_id or job_id or deterministic_id(qbit_hash),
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
    runtime_root: str | Path,
    staging_root: str | Path,
    library_root: str | Path,
    qbit_name: str | None = None,
    source_path: str | None = None,
    tmdb_id: int | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Bind a job to its sources and roots, then save and return it."""
    data = merge(
        path,
        notion_page_id=notion_page_id,
        qbit_hash=qbit_hash,
        runtime_root=runtime_root,
        staging_root=staging_root,
        library_root=library_root,
        qbit_name=qbit_name,
        source_path=source_path,
        tmdb_id=tmdb_id,
        job_id=job_id,
    )
    save(path, data)
    return data
