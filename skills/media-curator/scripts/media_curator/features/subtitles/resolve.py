"""Apply an agent-written subtitle rename plan under a staging root.

When placement reports a subtitle collision (D18) the agent writes a rename
plan and this module applies it within each file's own directory. Validation
is all-or-nothing: any invalid entry aborts the whole batch with no rename.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from media_curator.features.subtitles.naming import (
    FLAG_TOKENS,
    is_recognized_language_token,
)


def _relative_path_error(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return "file must be a non-empty string"
    if "\x00" in value:
        return f"file must be a safe relative path: {value!r}"
    if (
        value.startswith(("/", "\\"))
        or Path(value).is_absolute()
        or ".." in Path(value).parts
        or "\\" in value
        or (len(value) >= 2 and value[1] == ":")
    ):
        return f"file must be a safe relative path: {value!r}"
    return None


def _bare_name_error(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return "to must be a non-empty string"
    if (
        value in {".", ".."}
        or "\x00" in value
        or "/" in value
        or "\\" in value
        or Path(value).name != value
    ):
        return f"to must be a bare filename: {value!r}"
    return None


def _language_position_error(name: str) -> str | None:
    """Require a recognized language token to sit rightmost before flags."""
    tokens = [token for token in Path(name).stem.split(".") if token]
    while tokens and tokens[-1].lower() in FLAG_TOKENS:
        tokens.pop()
    recognized = [
        index for index, token in enumerate(tokens) if is_recognized_language_token(token)
    ]
    if recognized and recognized[-1] != len(tokens) - 1:
        return f"language token must sit rightmost before flags: {name}"
    return None


def _sibling_collision(source: Path, target_name: str) -> Path | None:
    """Return a sibling matching ``target_name`` case-folded, excluding source."""
    folded = target_name.casefold()
    for entry in sorted(source.parent.iterdir()):
        if entry.name.casefold() == folded and entry != source:
            return entry
    return None


def apply_subtitle_renames(
    staging_root: Path,
    renames: Sequence[Mapping[str, str]],
    *,
    dry_run: bool = False,
) -> dict[str, object]:
    """Rename staged files according to ``[{"file": rel, "to": name}]`` entries.

    Every entry is validated before any rename runs: the source must be a file
    under ``staging_root``, ``to`` must be one bare filename different from the
    current name, no sibling may case-fold collide with the target, and no two
    entries may target the same case-folded name in one directory. On dry run
    the validation still runs and the planned renames are reported, but no file
    is touched.
    """
    errors: list[str] = []
    root = Path(staging_root)
    planned = len(renames)
    if not root.is_dir():
        return {
            "renamed": [],
            "errors": [f"Staging root not found: {root}"],
            "planned": planned,
        }
    root = root.resolve()

    operations: list[tuple[Path, Path]] = []
    seen_sources: set[str] = set()
    claimed_targets: set[tuple[Path, str]] = set()

    for index, entry in enumerate(renames):
        label = f"renames[{index}]"
        if not isinstance(entry, Mapping):
            errors.append(f"{label} must be an object")
            continue
        file_value = entry.get("file")
        file_error = _relative_path_error(file_value)
        if file_error is not None:
            errors.append(f"{label}.{file_error}")
            continue
        assert isinstance(file_value, str)
        source = (root / file_value).resolve()
        if not source.is_relative_to(root):
            errors.append(f"{label}.file escapes staging root: {file_value}")
            continue
        if not source.is_file():
            errors.append(f"{label}.file not found: {file_value}")
            continue
        source_key = str(source).casefold()
        if source_key in seen_sources:
            errors.append(f"{label}.file duplicated in batch: {file_value}")
            continue

        to_value = entry.get("to")
        to_error = _bare_name_error(to_value)
        if to_error is not None:
            errors.append(f"{label}.{to_error}")
            continue
        assert isinstance(to_value, str)
        if to_value == source.name:
            errors.append(f"{label}.to is unchanged: {to_value!r}")
            continue
        language_error = _language_position_error(to_value)
        if language_error is not None:
            errors.append(f"{label}.{language_error}")
            continue

        target_key = (source.parent, to_value.casefold())
        if target_key in claimed_targets:
            errors.append(f"{label}.to duplicates a batch target: {to_value!r}")
            continue
        collision = _sibling_collision(source, to_value)
        if collision is not None:
            errors.append(f"{label}.to collides with existing sibling: {collision.name}")
            continue

        seen_sources.add(source_key)
        claimed_targets.add(target_key)
        operations.append((source, source.parent / to_value))

    if errors:
        return {"renamed": [], "errors": errors, "planned": planned}

    renamed: list[dict[str, str]] = []
    for source, destination in operations:
        if not dry_run:
            try:
                source.rename(destination)
            except OSError as exc:
                errors.append(f"Failed to rename {source.name} -> {destination.name}: {exc}")
                continue
        renamed.append({"source": str(source), "destination": str(destination)})
    return {"renamed": renamed, "errors": errors, "planned": planned}
