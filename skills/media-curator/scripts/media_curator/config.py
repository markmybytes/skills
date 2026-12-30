"""Per-host config.json location and runtime-root resolution."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def config_path() -> Path | None:
    """Per-host config location: ~/.config/media-curator/config.json on all platforms."""
    try:
        return Path.home() / ".config" / "media-curator" / "config.json"
    except RuntimeError:
        return None


def read_config() -> tuple[dict[str, Any], str | None]:
    """Return (config dict, error detail); a missing file is an empty config."""
    path = config_path()
    if path is None:
        return {}, "home directory could not be resolved"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, None
    except (OSError, UnicodeDecodeError) as exc:
        return {}, f"cannot read {path}: {exc}"
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return {}, f"cannot parse {path}: {exc}"
    if not isinstance(data, dict):
        return {}, f"cannot parse {path}: not a JSON object"
    return data, None


def load_config() -> dict[str, Any]:
    """Read config.json; missing or invalid files read as an empty config."""
    return read_config()[0]


def runtime_root_from(flag: Path | None) -> tuple[str | None, str | None]:
    """Resolve the runtime root from the --runtime-root flag or config.json."""
    if flag is not None:
        return str(flag), "flag"
    value = load_config().get("runtime_root")
    if isinstance(value, str) and value:
        return value, "config"
    return None, None
