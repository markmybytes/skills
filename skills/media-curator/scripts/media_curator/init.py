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


def home_env_path() -> Path:
    """Per-user env location: APPDATA on Windows, XDG config elsewhere."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "media-curator" / ".env"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "media-curator" / ".env"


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


def _ensure_env_file(
    location: Path | None,
    resolved_root: Path,
    checks: list[dict[str, Any]],
    errors: list[str],
) -> None:
    """Seed the env file at the given path, never overwriting.

    Precedence for the CLI loader: MC_ENV_FILE > CWD .env >
    job-root ``.media-curator/.env`` > home config. An env file found at
    any candidate is reported; seeding only happens at ``location`` when
    no env file exists anywhere. A seeded path off the auto-load chain is
    reported as such, because the CLI needs MC_ENV_FILE to find it (D25).
    """
    job_env = resolved_root / ".media-curator" / ".env"
    home_env = home_env_path()
    candidates: list[Path] = []
    explicit = os.environ.get("MC_ENV_FILE")
    if explicit:
        candidates.append(Path(explicit))
    candidates.append(Path(".env"))
    candidates.append(job_env)
    if home_env is not None:
        candidates.append(home_env)
    found = [str(p) for p in candidates if p.is_file()]
    if found:
        checks.append(_check("env_file", True, f"found {'; '.join(found)}"))
        return
    if location is None:
        checks.append(
            _check(
                "env_file",
                False,
                "not seeded: pass --env-location <path> (ask the user first)",
            )
        )
        return
    target = Path(location).expanduser()
    if target.is_dir():
        checks.append(_check("env_file", False, f"is a directory, not a file: {target}"))
        errors.append(f"Env location is a directory: {target}")
        return
    if target.exists():
        checks.append(_check("env_file", True, f"already present {target} (not overwritten)"))
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_ENV_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError as exc:
        checks.append(_check("env_file", False, f"cannot create {target}: {exc}"))
        errors.append(f"Failed to create env file {target}: {exc}")
        return
    on_chain = any(target.resolve() == candidate.resolve() for candidate in candidates)
    suffix = (
        "on the auto-load chain"
        if on_chain
        else "NOT on the auto-load chain: set MC_ENV_FILE to this path"
    )
    checks.append(
        _check(
            "env_file",
            True,
            f"created {target} ({suffix}; fill secrets, then re-run init)",
        )
    )


def run_init(
    job_root: Path,
    library_roots: dict[str, Path],
    *,
    live: bool = False,
    notion_client: NotionClient | None = None,
    qbit_client: QBitClient | None = None,
    ffmpeg_check: bool = True,
    env_location: Path | None = None,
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
        _ensure_env_file(env_location, resolved_root, checks, errors)

    resolved_libraries: dict[str, str] = {}
    for key, path in library_roots.items():
        resolved = Path(path).expanduser().resolve()
        resolved_libraries[key] = str(resolved)
        ok = Path(path).is_dir()
        checks.append(_check(f"library_root:{key}", ok, str(resolved) if ok else "not a directory"))
        if not ok:
            errors.append(f"library_root {key} does not exist or is not a directory: {path}")

    layout: dict[str, Any] = {
        "job_files": str(jobs_dir),
        "staging_pattern": f"{staging_dir.as_posix()}/<job_id>/",
        "library_roots": resolved_libraries,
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
