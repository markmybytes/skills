"""Replace an existing show or season with a validated candidate."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

ARTWORK_STEMS = frozenset({"poster", "fanart", "backdrop", "logo", "clearlogo", "folder", "thumb"})
IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp"})


@dataclass
class ReplaceResult:
    """Outcome of a candidate replacement.

    Attributes:
        destination: Final path of the promoted candidate.
        inherited: (source, destination) pairs copied from target into candidate.
        backup: Path the previous target was renamed to, if any.
        errors: Failures; a failed promotion is rolled back to the target when possible.
    """

    destination: Path
    inherited: list[tuple[Path, Path]] = field(default_factory=list)
    backup: Path | None = None
    errors: list[str] = field(default_factory=list)


def _season_dir(root: Path, season: int) -> Path:
    """Resolve a season directory, preferring the zero-padded spelling."""
    padded = root / f"Season {season:02d}"
    return padded if padded.is_dir() else root / f"Season {season}"


def _is_artwork(rel: Path) -> bool:
    """Whether a path looks like a recognised artwork file."""
    return rel.stem.lower() in ARTWORK_STEMS and rel.suffix.lower() in IMAGE_SUFFIXES


def _is_inheritable(rel: Path, *, show_level: bool) -> bool:
    """Whether a target file should be inherited by the candidate.

    Show-level inheritance is limited to tvshow.nfo and artwork so episode NFOs
    are never copied across different relative paths.
    """
    if _is_artwork(rel):
        return True
    name = rel.name.lower()
    return name == "tvshow.nfo" if show_level else name.endswith(".nfo")


def _inherit(
    src_root: Path,
    dst_root: Path,
    result: ReplaceResult,
    *,
    show_level: bool,
    dry_run: bool,
) -> None:
    """Copy inheritable files missing from the candidate tree."""
    for src in sorted(src_root.rglob("*")):
        rel = src.relative_to(src_root)
        if not src.is_file() or not _is_inheritable(rel, show_level=show_level):
            continue
        dst = dst_root / rel
        if dst.exists():
            continue
        result.inherited.append((src, dst))
        if dry_run:
            continue
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        except OSError as e:
            result.inherited.pop()
            result.errors.append(f"Inherit failed: {src} -> {dst}: {e}")


def replace_candidate(
    candidate_root: Path,
    target_root: Path,
    *,
    scope: Literal["series", "season"],
    season: int | None = None,
    dry_run: bool = False,
) -> ReplaceResult:
    """Promote a candidate show/season over the existing target.

    Missing NFO and artwork files are copied from the target into the candidate
    first, so the promoted tree keeps its metadata. The target is then renamed
    to a sibling backup and the candidate is renamed into its place. The backup
    is never deleted.

    Args:
        candidate_root: New show directory (or its parent for season scope).
        target_root: Existing show directory to replace.
        scope: 'series' swaps the whole show; 'season' swaps one season folder.
        season: Season number, required for 'season' scope.
        dry_run: If True, report planned work without touching the filesystem.

    Returns:
        Result with inherited files, backup path, final destination and errors.

    Raises:
        ValueError: If a root is not a directory, or the season input is invalid.
    """
    if not candidate_root.is_dir():
        raise ValueError(f"Candidate is not a directory: {candidate_root}")
    if not target_root.is_dir():
        raise ValueError(f"Target is not a directory: {target_root}")

    source: Path
    if scope == "season":
        if season is None or season < 0:
            raise ValueError("Season scope requires season >= 0")
        source = _season_dir(candidate_root, season)
        if not source.is_dir():
            raise ValueError(f"Candidate season directory missing: {source}")
        destination = _season_dir(target_root, season)
    elif scope == "series":
        source = candidate_root
        destination = target_root
    else:
        raise ValueError(f"Unknown scope: {scope}")

    result = ReplaceResult(destination=destination)
    if scope == "season":
        # Show-level metadata lives above the season folder being swapped.
        _inherit(target_root, candidate_root, result, show_level=True, dry_run=dry_run)
    _inherit(destination, source, result, show_level=False, dry_run=dry_run)

    backup = destination.with_name(f"{destination.name}.backup-{datetime.now():%Y%m%d-%H%M%S}")
    result.backup = backup
    if dry_run:
        return result

    try:
        destination.rename(backup)
    except OSError as e:
        result.backup = None
        result.errors.append(f"Backup rename failed: {destination} -> {backup}: {e}")
        return result

    try:
        source.rename(destination)
    except OSError as e:
        result.errors.append(f"Promote rename failed: {source} -> {destination}: {e}")
        try:
            backup.rename(destination)
        except OSError as rollback_error:
            result.errors.append(f"Rollback failed: {backup} -> {destination}: {rollback_error}")
        else:
            result.backup = None

    return result


def promote_candidate(
    candidate_root: Path,
    destination: Path,
    *,
    dry_run: bool = False,
) -> ReplaceResult:
    """Move a new candidate into a library path that does not exist yet."""
    if not candidate_root.is_dir():
        raise ValueError(f"Candidate is not a directory: {candidate_root}")
    if destination.exists():
        raise ValueError(f"Destination already exists: {destination}")

    result = ReplaceResult(destination=destination)
    if dry_run:
        return result

    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        candidate_root.rename(destination)
    except OSError as exc:
        result.errors.append(f"Promote rename failed: {candidate_root} -> {destination}: {exc}")
    return result
