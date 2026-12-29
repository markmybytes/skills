"""Read-only host preflight: resolve the runtime data root and report its setup state."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from media_curator import init as init_mod

_NO_RUNTIME_ROOT_MESSAGE = (
    "MC_RUNTIME_ROOT is not set on this host. Ask the user: set up a new runtime data "
    "root, or use an existing one. Recommended default: place .media-curator/ under the "
    "library root (the media share root), e.g. <library root>/.media-curator/. Then ask "
    "for the share root path as this host mounts it. Then run: "
    "init --runtime-root <path>. Never guess the path. Never ask the user to write an env "
    "file by hand."
)
_RUNTIME_ROOT_MISSING_MESSAGE = (
    "MC_RUNTIME_ROOT={path} (from {source}) is not an existing directory on this host. "
    "Ask the user to confirm this host's mount path. Do not run init or any task until "
    "it exists."
)
_NEEDS_INIT_MESSAGE = (
    "{path} has no .media-curator/ directory. Ask the user: create a new runtime data root at "
    "this path, or use another path. Recommended default: place .media-curator/ under the "
    "library root (the media share root), e.g. <library root>/.media-curator/. Create only "
    "after the user confirms: run init --runtime-root {path}."
)
_NEEDS_CONTEXT_MESSAGE = (
    "CONTEXT.md at {context_file} is missing or still has the STATUS: template line. "
    "Ask the user about every entry in top_level_dirs: which Destination value it serves, "
    "or that it is not a library. Never infer from a name. Write the answers into "
    "Environment, then remove the STATUS: template line only after the user approves. "
    "Missing file: run init --runtime-root {path} first. Start no task before this is done."
)
_READY_MESSAGE = (
    "Host is ready. Report the observed state and suggest one next step. Write nothing "
    "before the user approves."
)


def _read_env_value(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return None
    value = init_mod._env_file_value(text, "MC_RUNTIME_ROOT")
    return value if value else None


def _resolve_runtime_root() -> tuple[str | None, str | None]:
    env_value = os.environ.get("MC_RUNTIME_ROOT")
    if env_value:
        return env_value, "real_env"
    env_file = os.environ.get("MC_ENV_FILE")
    if env_file:
        value = _read_env_value(Path(env_file))
        if value:
            return value, "MC_ENV_FILE"
    value = _read_env_value(Path(".env"))
    if value:
        return value, "cwd_env"
    home_env = init_mod.home_env_path()
    if home_env is not None:
        value = _read_env_value(home_env)
        if value:
            return value, "home_file"
    return None, None


def _context_ready(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return False
    return not any("STATUS: template" in line for line in text.splitlines())


def run_preflight() -> dict[str, Any]:
    raw_root, resolved_from = _resolve_runtime_root()
    if raw_root is None or resolved_from is None:
        return {
            "state": "no_runtime_root",
            "runtime_root": None,
            "resolved_from": None,
            "context_file": None,
            "top_level_dirs": [],
            "message": _NO_RUNTIME_ROOT_MESSAGE,
        }
    root = Path(raw_root)
    runtime_root = str(root)
    if not root.is_dir():
        return {
            "state": "runtime_root_missing",
            "runtime_root": runtime_root,
            "resolved_from": resolved_from,
            "context_file": None,
            "top_level_dirs": [],
            "message": _RUNTIME_ROOT_MISSING_MESSAGE.format(
                path=runtime_root, source=resolved_from
            ),
        }
    context_file = str(root / ".media-curator" / "CONTEXT.md")
    if not (root / ".media-curator").is_dir():
        return {
            "state": "needs_init",
            "runtime_root": runtime_root,
            "resolved_from": resolved_from,
            "context_file": context_file,
            "top_level_dirs": [],
            "message": _NEEDS_INIT_MESSAGE.format(path=runtime_root),
        }
    top_level_dirs = init_mod._top_level_dirs(root)
    if not _context_ready(Path(context_file)):
        return {
            "state": "needs_context",
            "runtime_root": runtime_root,
            "resolved_from": resolved_from,
            "context_file": context_file,
            "top_level_dirs": top_level_dirs,
            "message": _NEEDS_CONTEXT_MESSAGE.format(context_file=context_file, path=runtime_root),
        }
    return {
        "state": "ready",
        "runtime_root": runtime_root,
        "resolved_from": resolved_from,
        "context_file": context_file,
        "top_level_dirs": top_level_dirs,
        "message": _READY_MESSAGE,
    }
