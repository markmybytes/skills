"""Split a multi-item staging root into per-item subdirectories.

A single torrent holding several movies or several series lands in one staging
root; organize expects one item per root. The agent writes a split plan mapping
staged relative paths to item names, and this module moves each planned file
under ``<staging_root>/_items/<name>/``, preserving its relative sub-path.

Validation is two-phase: the whole plan is checked first (missing sources,
duplicates, videos, destination collisions), and only a clean plan transfers
files. Unplanned files are left where they are.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_video
from media_curator.features.organize.movie import existing_destination, folder_name_error

ITEMS_DIR = "_items"


class SplitPlanError(ValueError):
    """Raised when a split plan is invalid."""


class SplitItem(TypedDict):
    """One planned item and the staged files assigned to it."""

    name: str
    files: list[str]


class SplitPlan(TypedDict):
    """Agent-written split plan: items with names and staged relative paths."""

    items: list[SplitItem]


@dataclass
class SplitItemResult:
    """Outcome for one item of a split."""

    name: str
    destination: Path
    files_moved: list[Path] = field(default_factory=list)
    files_skipped: list[Path] = field(default_factory=list)


@dataclass
class SplitResult:
    """Outcome of a split.

    ``files_moved``/``files_skipped`` hold destination paths. ``planned`` is the
    total number of files listed in the plan, even when validation fails.
    """

    items: list[SplitItemResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    planned: int = 0

    def to_dict(self) -> dict[str, object]:
        """Convert to a JSON-serializable object."""
        return {
            "items": [
                {
                    "name": item.name,
                    "destination": str(item.destination),
                    "files_moved": [str(path) for path in item.files_moved],
                    "files_skipped": [str(path) for path in item.files_skipped],
                }
                for item in self.items
            ],
            "errors": list(self.errors),
            "planned": self.planned,
        }


def _relative_path(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SplitPlanError(f"{field_name} must be a non-empty string")
    if (
        value.startswith(("/", "\\"))
        or Path(value).is_absolute()
        or ".." in Path(value).parts
        or "\\" in value
        or "\x00" in value
        or (len(value) >= 2 and value[1] == ":")
    ):
        raise SplitPlanError(f"{field_name} must be a safe relative path")
    return value


def _item_from_dict(value: object, index: int) -> SplitItem:
    if not isinstance(value, dict):
        raise SplitPlanError(f"items[{index}] must be an object")

    name = value.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SplitPlanError(f"items[{index}].name must be a non-empty string")
    name_error = folder_name_error(name)
    if name_error is not None:
        raise SplitPlanError(f"items[{index}].name: {name_error}")

    raw_files = value.get("files")
    if not isinstance(raw_files, list) or not raw_files:
        raise SplitPlanError(f"items[{index}].files must be a non-empty array")
    files = [
        _relative_path(entry, f"items[{index}].files[{file_index}]")
        for file_index, entry in enumerate(raw_files)
    ]
    return {"name": name, "files": files}


def _plan_from_dict(value: object) -> SplitPlan:
    if not isinstance(value, dict):
        raise SplitPlanError("split plan must be an object")
    raw_items = value.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        raise SplitPlanError("items must be a non-empty array")
    return {"items": [_item_from_dict(item, index) for index, item in enumerate(raw_items)]}


def load_split_plan(path: Path) -> SplitPlan:
    """Load and structurally validate a split plan from JSON.

    Raises:
        SplitPlanError: The file cannot be read, is not JSON, or is invalid.
    """
    try:
        value: object = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SplitPlanError(f"cannot read split plan {path}: {exc}") from exc
    return _plan_from_dict(value)


def _items_entry(root: Path) -> Path | None:
    """Return any staging entry whose name case-folds to ``_items``."""
    for entry in sorted(root.iterdir()):
        if entry.name.casefold() == ITEMS_DIR.casefold():
            return entry
    return None


def split_staging(
    staging_root: Path,
    plan: Mapping[str, object],
    *,
    dry_run: bool = False,
    copy: bool = False,
) -> SplitResult:
    """Move planned files into ``<staging_root>/_items/<name>/``.

    Validation runs completely before any transfer. Missing sources, duplicate
    assignments, paths escaping the staging root, items without a video, and
    destination collisions abort the split with no files moved. An existing
    destination with the same size is skipped; a different size is an error.

    Args:
        staging_root: Staging root holding the torrent contents.
        plan: Split plan (as returned by ``load_split_plan``).
        dry_run: Validate and report planned transfers without touching disk.
        copy: Copy files instead of moving them.

    Returns:
        Result with per-item moved/skipped destinations, errors and planned count.
    """
    result = SplitResult()
    try:
        parsed = _plan_from_dict(dict(plan))
    except (SplitPlanError, TypeError, ValueError) as exc:
        result.errors.append(str(exc))
        return result

    items = parsed["items"]
    planned = sum(len(item["files"]) for item in items)
    result.planned = planned

    root = Path(staging_root)
    if not root.is_dir():
        result.errors.append(f"Staging root not found: {root}")
        return result
    root = root.resolve()

    errors: list[str] = []

    seen_names: dict[str, str] = {}
    for item in items:
        key = item["name"].casefold()
        if key in seen_names:
            errors.append(f"Duplicate item name: {item['name']!r}")
        else:
            seen_names[key] = item["name"]

    assigned: dict[str, str] = {}
    for item in items:
        for rel in item["files"]:
            key = rel.casefold()
            previous = assigned.get(key)
            if previous is not None:
                errors.append(
                    f"Duplicate file in split plan: {rel} ({previous} and {item['name']})"
                )
            else:
                assigned[key] = item["name"]

    entries: list[tuple[str, Path, Path]] = []
    for item in items:
        name = item["name"]
        item_dir = root / ITEMS_DIR / name
        has_video = False
        for rel in item["files"]:
            rel_path = Path(rel)
            if is_video(rel_path):
                has_video = True
            src = root / rel_path
            resolved_src = src.resolve()
            if not resolved_src.is_relative_to(root):
                errors.append(f"Planned path escapes staging root: {rel}")
                continue
            if not resolved_src.exists():
                errors.append(f"Planned file not found: {rel}")
                continue
            if not resolved_src.is_file():
                errors.append(f"Planned path is not a file: {rel}")
                continue
            entries.append((name, src, item_dir / rel_path))
        if not has_video:
            errors.append(f"Item has no video file: {name}")

    seen_destinations: dict[str, Path] = {}
    for _name, _src, dest in entries:
        key = dest.as_posix().casefold()
        previous_dest = seen_destinations.get(key)
        if previous_dest is not None:
            errors.append(f"Destination collision: {previous_dest} and {dest}")
        else:
            seen_destinations[key] = dest

    entry = _items_entry(root)
    if entry is not None:
        if entry.name != ITEMS_DIR or entry.is_symlink() or not entry.is_dir():
            errors.append(f"Staging namespace collision: {entry}")
        else:
            recognized = [
                dest
                for _name, _src, dest in entries
                if dest.exists() or dest.is_symlink() or existing_destination(dest) is not None
            ]
            if not recognized:
                errors.append(f"Staging namespace collision: {entry}")

    to_move: list[tuple[str, Path, Path]] = []
    skipped: dict[str, list[Path]] = {item["name"]: [] for item in items}
    for name, src, dest in entries:
        existing = existing_destination(dest)
        if existing is not None:
            if existing.is_dir():
                errors.append(f"Destination is a directory: {existing}")
            elif existing.stat().st_size == src.stat().st_size:
                skipped[name].append(dest)
            else:
                errors.append(
                    f"Destination exists with different size: {existing} "
                    f"(source {src.stat().st_size}, destination {existing.stat().st_size})"
                )
            continue
        parent = dest.parent
        while parent != root and not parent.exists():
            parent = parent.parent
        if not parent.is_dir():
            errors.append(f"Destination parent is not a directory: {parent}")
            continue
        to_move.append((name, src, dest))

    if errors:
        result.errors.extend(errors)
        return result

    result_by_name: dict[str, SplitItemResult] = {}
    for item in items:
        name = item["name"]
        item_result = SplitItemResult(
            name=name,
            destination=root / ITEMS_DIR / name,
            files_skipped=skipped[name],
        )
        result_by_name[name] = item_result
        result.items.append(item_result)

    file_ops = FileOps(
        dry_run=dry_run,
        transfer_mode="copy" if copy else "move",
        logger=lambda _line: None,
    )
    for name, src, dest in to_move:
        try:
            file_ops.move_file(src, dest)
        except OSError as exc:
            result.errors.append(f"Failed to transfer {src} -> {dest}: {exc}")
            continue
        result_by_name[name].files_moved.append(dest)

    return result
