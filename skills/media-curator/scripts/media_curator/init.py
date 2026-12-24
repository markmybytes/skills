"""Workspace setup and environment verification for media-curator.

The setup is idempotent: re-running reports what already existed and only
creates the missing ``.media-curator`` directories. Hard failures land in
``errors``; ffmpeg/ffprobe availability is report-only.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from media_curator.features.inspect import probe_available
from media_curator.services.notion import NotionClient
from media_curator.services.qbittorrent import QBitClient

REQUIRED_ENV = ("MC_NOTION_TOKEN", "MC_NOTION_DATA_SOURCE_ID", "MC_QBIT_URL")
_CONTEXT_TEMPLATE = Path(__file__).parent / "templates" / "CONTEXT.template.md"
_ENV_TEMPLATE = Path(__file__).parent / "templates" / "env.sample"


def home_env_path() -> Path | None:
    """Per-host env location: APPDATA on Windows, XDG config elsewhere."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if not appdata:
            return None
        return Path(appdata) / "media-curator" / ".env"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "media-curator" / ".env"
    userhome = os.environ.get("HOME")
    if not userhome:
        return None
    return Path(userhome) / ".config" / "media-curator" / ".env"


@dataclass
class InitReport:
    """Result of one ``init`` run: layout, checks and hard errors."""

    job_root: str
    layout: dict[str, Any] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable view of the report."""
        return {
            "job_root": self.job_root,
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


def _without_job_root(text: str) -> str:
    """Drop any MC_JOB_ROOT assignment from dotenv text."""
    kept: list[str] = []
    for line in text.splitlines(keepends=True):
        parsed = _parse_env_assignment(line)
        if parsed is not None and parsed[0] == "MC_JOB_ROOT":
            continue
        kept.append(line)
    return "".join(kept)


def _seed_home_env(resolved_root: Path, checks: list[dict[str, Any]], errors: list[str]) -> None:
    """Seed the per-host home file with MC_JOB_ROOT; never overwrite."""
    home_env = home_env_path()
    if home_env is None:
        checks.append(_check("env_home", False, "home directory could not be resolved; not seeded"))
        return
    if home_env.exists():
        try:
            content = home_env.read_text(encoding="utf-8")
        except OSError as exc:
            checks.append(_check("env_home", False, f"cannot read {home_env}: {exc}"))
            return
        value = _env_file_value(content, "MC_JOB_ROOT")
        expected = str(resolved_root)
        if value is None:
            checks.append(_check("env_home", False, "MC_JOB_ROOT missing"))
        elif value != expected:
            checks.append(_check("env_home", False, f"differs: {value}"))
        else:
            checks.append(_check("env_home", True, f"already present {home_env}"))
        return
    try:
        home_env.parent.mkdir(parents=True, exist_ok=True)
        home_env.write_text(
            "# media-curator per-host settings: this host's mount of the job root\n"
            f"MC_JOB_ROOT={resolved_root}\n",
            encoding="utf-8",
        )
    except OSError as exc:
        checks.append(_check("env_home", False, f"cannot create {home_env}: {exc}"))
        errors.append(f"Failed to create home env file {home_env}: {exc}")
        return
    checks.append(_check("env_home", True, f"created {home_env}"))


def _seed_share_env(resolved_root: Path, checks: list[dict[str, Any]], errors: list[str]) -> None:
    """Seed the shared <job_root>/.media-curator/.env from the template; never overwrite."""
    share_env = resolved_root / ".media-curator" / ".env"
    if share_env.exists():
        try:
            content = share_env.read_text(encoding="utf-8")
        except OSError as exc:
            checks.append(_check("env_share", False, f"cannot read {share_env}: {exc}"))
            return
        checks.append(_check("env_share", True, f"already present {share_env}"))
        if _env_file_value(content, "MC_JOB_ROOT") is not None:
            checks.append(
                _check(
                    "env_job_root_in_share",
                    False,
                    "MC_JOB_ROOT belongs in the per-host home file",
                )
            )
        return
    try:
        share_env.parent.mkdir(parents=True, exist_ok=True)
        template = _ENV_TEMPLATE.read_text(encoding="utf-8")
        share_env.write_text(_without_job_root(template), encoding="utf-8")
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


def run_init(
    job_root: Path,
    library_roots: dict[str, list[Path]],
    *,
    live: bool = False,
    notion_client: NotionClient | None = None,
    qbit_client: QBitClient | None = None,
    ffmpeg_check: bool = True,
) -> InitReport:
    """Validate the workspace and create its ``.media-curator`` directories."""
    job_root = Path(job_root)
    resolved_root = job_root.expanduser().resolve()
    jobs_dir = resolved_root / ".media-curator" / "jobs"
    staging_dir = resolved_root / ".media-curator" / "staging"
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    root_ok = job_root.is_dir()
    checks.append(_check("job_root", root_ok, str(resolved_root) if root_ok else "not a directory"))
    if not root_ok:
        errors.append(f"job_root does not exist or is not a directory: {job_root}")
    else:
        _ensure_dir("jobs_dir", jobs_dir, checks, errors)
        _ensure_dir("staging_dir", staging_dir, checks, errors)
        _ensure_context_file(resolved_root / ".media-curator" / "CONTEXT.md", checks, errors)
        _seed_home_env(resolved_root, checks, errors)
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
        job_root=str(resolved_root),
        layout=layout,
        checks=checks,
        errors=errors,
    )
