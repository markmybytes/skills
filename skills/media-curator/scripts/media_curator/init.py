"""Workspace setup and environment verification for media-curator.

The setup is idempotent: re-running reports what already existed and only
creates the missing ``.media-curator`` directories. Hard failures land in
``errors``; ffmpeg/ffprobe availability is report-only.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from media_curator import config
from media_curator.features.inspect import probe_available
from media_curator.services.notion import NotionClient
from media_curator.services.qbittorrent import QBitClient

REQUIRED_ENV = ("MC_NOTION_TOKEN", "MC_NOTION_DATA_SOURCE_ID", "MC_QBIT_URL")
_CONTEXT_TEMPLATE = Path(__file__).parent / "templates" / "CONTEXT.template.md"
_ENV_TEMPLATE = Path(__file__).parent / "templates" / "env.sample"


@dataclass
class InitReport:
    """Result of one ``init`` run: layout, checks and hard errors."""

    runtime_root: str
    layout: dict[str, Any] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable view of the report."""
        return {
            "runtime_root": self.runtime_root,
            "layout": self.layout,
            "checks": self.checks,
            "errors": self.errors,
        }


def _check(name: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _ensure_dir(
    name: str, directory: Path, checks: list[dict[str, Any]], errors: list[str]
) -> None:
    """Create ``directory`` if missing and record whether it already existed."""
    existed = directory.is_dir()
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        checks.append(_check(name, False, f"cannot create {directory}: {exc}"))
        errors.append(f"Failed to create {name} directory {directory}: {exc}")
        return
    detail = f"{'already present' if existed else 'created'} {directory}"
    checks.append(_check(name, True, detail))


def _ping(
    label: str,
    name: str,
    ping: Callable[[], str],
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    """Run one live ping callable, reporting ok or the error text."""
    try:
        detail = ping()
    except Exception as exc:
        checks.append(_check(name, False, str(exc)))
        errors.append(f"{label} failed: {exc}")
        return
    checks.append(_check(name, True, detail or "ok"))


def _ensure_context_file(target: Path, checks: list[dict[str, Any]], errors: list[str]) -> None:
    """Copy the packaged CONTEXT.template.md skeleton when absent."""
    if target.exists():
        checks.append(_check("context_file", True, f"already present {target}"))
        return
    try:
        target.write_text(_CONTEXT_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError as exc:
        checks.append(_check("context_file", False, f"cannot create {target}: {exc}"))
        errors.append(f"Failed to create context file {target}: {exc}")
        return
    checks.append(
        _check(
            "context_file",
            True,
            f"created {target} (unfilled skeleton: complete Environment before first use)",
        )
    )


def _parse_env_assignment(line: str) -> tuple[str, str] | None:
    """Parse one dotenv assignment line into a key/value pair."""
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if stripped.startswith("export "):
        stripped = stripped[len("export ") :].strip()
    key, separator, value = stripped.partition("=")
    if not separator:
        return None
    key = key.strip()
    if not key:
        return None
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return key, value


def _env_file_value(text: str, name: str) -> str | None:
    """Return the first value assigned to ``name`` in dotenv text."""
    for line in text.splitlines():
        parsed = _parse_env_assignment(line)
        if parsed is not None and parsed[0] == name:
            return parsed[1]
    return None


def _seed_config(
    resolved_root: Path,
    qbit_mount: Path | None,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    """Seed config.json with runtime_root and qbit_mount; never overwrite an existing key."""
    path = config.config_path()
    if path is None:
        checks.append(
            _check("runtime_root", False, "home directory could not be resolved; not seeded")
        )
        checks.append(
            _check("qbit_mount", False, "home directory could not be resolved; not seeded")
        )
        return
    data, read_error = config.read_config()
    if read_error is not None:
        checks.append(_check("runtime_root", False, read_error))
        checks.append(_check("qbit_mount", False, read_error))
        return
    expected_root = str(resolved_root)
    expected_mount = str(qbit_mount.expanduser().resolve()) if qbit_mount is not None else None
    root_value = data.get("runtime_root")
    if not isinstance(root_value, str) or not root_value:
        data["runtime_root"] = expected_root
        root_action = "created"
    elif root_value != expected_root:
        root_action = "differs"
    else:
        root_action = "already"
    mount_value = data.get("qbit_mount")
    if not isinstance(mount_value, str) or not mount_value:
        if expected_mount is not None:
            data["qbit_mount"] = expected_mount
            mount_action = "created"
        else:
            mount_action = "missing"
    elif expected_mount is not None and mount_value != expected_mount:
        mount_action = "differs"
    else:
        mount_action = "already"
    if root_action == "created" or mount_action == "created":
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            detail = f"cannot create {path}: {exc}"
            checks.append(_check("runtime_root", False, detail))
            checks.append(_check("qbit_mount", False, detail))
            errors.append(f"Failed to create config file {path}: {exc}")
            return
    if root_action == "created":
        checks.append(_check("runtime_root", True, f"created {path}"))
    elif root_action == "differs":
        checks.append(_check("runtime_root", False, f"differs: {root_value}"))
    else:
        checks.append(_check("runtime_root", True, f"already present {path}"))
    if mount_action == "created":
        checks.append(_check("qbit_mount", True, f"created {path}"))
    elif mount_action == "differs":
        checks.append(_check("qbit_mount", False, f"differs: {mount_value}"))
    elif mount_action == "missing":
        checks.append(_check("qbit_mount", False, "qbit_mount missing"))
    else:
        checks.append(_check("qbit_mount", True, f"already present {path}"))


def _seed_share_env(resolved_root: Path, checks: list[dict[str, Any]], errors: list[str]) -> None:
    """Seed the shared <runtime_root>/.media-curator/.env from the template; never overwrite."""
    share_env = resolved_root / ".media-curator" / ".env"
    if share_env.exists():
        try:
            content = share_env.read_text(encoding="utf-8")
        except OSError as exc:
            checks.append(_check("env_share", False, f"cannot read {share_env}: {exc}"))
            return
        checks.append(_check("env_share", True, f"already present {share_env}"))
        if _env_file_value(content, "MC_RUNTIME_ROOT") is not None:
            checks.append(
                _check(
                    "env_runtime_root_in_share",
                    False,
                    "runtime_root belongs in config.json, not the share env",
                )
            )
        return
    try:
        share_env.parent.mkdir(parents=True, exist_ok=True)
        share_env.write_text(_ENV_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError as exc:
        checks.append(_check("env_share", False, f"cannot create {share_env}: {exc}"))
        errors.append(f"Failed to create share env file {share_env}: {exc}")
        return
    checks.append(_check("env_share", True, f"created {share_env}"))


def _top_level_dirs(root: Path) -> list[str]:
    """Sorted names of non-hidden directories directly under ``root``."""
    try:
        return sorted(
            entry.name
            for entry in root.iterdir()
            if entry.is_dir() and not entry.name.startswith(".")
        )
    except OSError:
        return []


def _is_template_context(text: str) -> bool:
    return any(line.strip().startswith("STATUS: template") for line in text.splitlines())


def _render_context(
    template: str,
    library_roots: list[tuple[str, str]],
    notes: list[str],
    *,
    today: str,
) -> str:
    """Fill the Environment block and append dated notes to template text."""
    lines = [
        line for line in template.splitlines() if not line.strip().startswith("STATUS: template")
    ]
    grouped: dict[str, list[str]] = {}
    for key, path in library_roots:
        grouped.setdefault(key, []).append(path)
    env_lines = ["share_root:        <identifier of the media share, not a mountable path>"]
    for key, paths in grouped.items():
        env_lines.append(f"library_root/{key}: {', '.join(paths)}")
    env_lines.append(f"verified:          {today}")
    env_index = next((i for i, line in enumerate(lines) if line.strip() == "## Environment"), None)
    if env_index is not None:
        open_index = next(
            (i for i in range(env_index + 1, len(lines)) if lines[i].strip() == "```"), None
        )
        if open_index is not None:
            close_index = next(
                (i for i in range(open_index + 1, len(lines)) if lines[i].strip() == "```"),
                None,
            )
            if close_index is not None:
                lines = [*lines[: open_index + 1], *env_lines, *lines[close_index:]]
    content = "\n".join(lines).rstrip("\n") + "\n"
    if notes:
        content += "\n" + "\n".join(f"- {today}: {note}" for note in notes) + "\n"
    return content


def fill_context_file(
    path: Path,
    library_roots: list[tuple[str, str]],
    notes: list[str],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Fill a missing or template CONTEXT.md; refuse to overwrite a filled one."""
    target = Path(path)
    if target.exists():
        try:
            text = target.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"Cannot read CONTEXT.md at {target}: {exc}") from exc
        if not _is_template_context(text):
            raise ValueError(
                f"CONTEXT.md is filled at {target} — append via dated entries instead, "
                "never overwrite"
            )
    else:
        text = _CONTEXT_TEMPLATE.read_text(encoding="utf-8")
    content = _render_context(text, library_roots, notes, today=date.today().isoformat())
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return {
        "file": str(target),
        "dry_run": dry_run,
        "written": not dry_run,
        "content": content,
    }


def run_init(
    runtime_root: Path,
    library_roots: dict[str, list[Path]],
    *,
    live: bool = False,
    notion_client: NotionClient | None = None,
    qbit_client: QBitClient | None = None,
    qbit_mount: Path | None = None,
    ffmpeg_check: bool = True,
) -> InitReport:
    """Validate the workspace and create its ``.media-curator`` directories."""
    runtime_root = Path(runtime_root)
    resolved_root = runtime_root.expanduser().resolve()
    jobs_dir = resolved_root / ".media-curator" / "jobs"
    staging_dir = resolved_root / ".media-curator" / "staging"
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    root_ok = runtime_root.is_dir()
    if not root_ok:
        checks.append(_check("runtime_root", False, "not a directory"))
        errors.append(f"runtime_root does not exist or is not a directory: {runtime_root}")
    else:
        _ensure_dir("jobs_dir", jobs_dir, checks, errors)
        _ensure_dir("staging_dir", staging_dir, checks, errors)
        _ensure_context_file(resolved_root / ".media-curator" / "CONTEXT.md", checks, errors)
        _seed_config(resolved_root, qbit_mount, checks, errors)
        _seed_share_env(resolved_root, checks, errors)

    resolved_libraries: dict[str, list[str]] = {}
    for key, paths in library_roots.items():
        resolved_paths: list[str] = []
        resolved_libraries[key] = resolved_paths
        for path in paths:
            resolved = Path(path).expanduser().resolve()
            resolved_paths.append(str(resolved))
            ok = Path(path).is_dir()
            checks.append(
                _check(
                    f"library_root:{key}",
                    ok,
                    str(resolved) if ok else f"not a directory: {resolved}",
                )
            )
            if not ok:
                errors.append(f"library_root {key} does not exist or is not a directory: {path}")

    layout: dict[str, Any] = {
        "job_files": str(jobs_dir),
        "staging_pattern": f"{staging_dir.as_posix()}/<job_id>/",
        "library_roots": resolved_libraries,
        "top_level_dirs": _top_level_dirs(resolved_root) if root_ok else [],
    }

    missing_env = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    for name in REQUIRED_ENV:
        present = name not in missing_env
        checks.append(_check(f"env:{name}", present, "present" if present else "missing"))
    for name in missing_env:
        errors.append(f"Missing required environment variable: {name}")

    if live:
        data_source_id = os.environ.get("MC_NOTION_DATA_SOURCE_ID")

        def notion_ping() -> str:
            if not data_source_id:
                raise ValueError("MC_NOTION_DATA_SOURCE_ID is required")
            assert notion_client is not None
            notion_client.query_data_source(data_source_id, page_size=1)
            return "data source query ok"

        if notion_client is not None:
            _ping("Notion ping", "notion_ping", notion_ping, checks, errors)
        elif not missing_env:
            checks.append(_check("notion_ping", False, "client not provided"))
            errors.append("Notion ping failed: client not provided")

        def qbit_ping() -> str:
            assert qbit_client is not None
            torrents = qbit_client.torrents()
            return f"{len(torrents)} torrent(s) listed"

        if qbit_client is not None:
            _ping("qBittorrent ping", "qbit_ping", qbit_ping, checks, errors)
        elif not missing_env:
            checks.append(_check("qbit_ping", False, "client not provided"))
            errors.append("qBittorrent ping failed: client not provided")

    if ffmpeg_check:
        available = probe_available()
        checks.append(
            _check(
                "ffmpeg",
                available,
                "available" if available else "missing (ffprobe not on PATH)",
            )
        )

    return InitReport(
        runtime_root=str(resolved_root),
        layout=layout,
        checks=checks,
        errors=errors,
    )
