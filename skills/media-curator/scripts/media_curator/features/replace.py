"""Replace an existing show or season with a validated candidate."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from media_curator import job as job_state

ARTWORK_STEMS = frozenset({"poster", "fanart", "backdrop", "logo", "clearlogo", "folder", "thumb"})
IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp"})
PURE_ADD_NOTE = "pure add, no backup"
MERGE_NOTE = "no backup; nothing deleted or overwritten"
MERGE_COLLISION_PREVIEW = 5


@dataclass
class ReplaceResult:
    """Outcome of a candidate replacement.

    Attributes:
        destination: Final path of the promoted candidate.
        inherited: (source, destination) pairs copied from target into candidate.
        backup: Path the previous target was renamed to, if any.
        missing_files: Target files the candidate lacks and inheritance will not restore.
        errors: Failures; a failed promotion is rolled back to the target when possible.
        notes: Human-readable plan notes, e.g. a pure add has no backup.
        stays_in_place: Candidate season folders other than the requested one, left untouched.
    """

    destination: Path
    inherited: list[tuple[Path, Path]] = field(default_factory=list)
    backup: Path | None = None
    missing_files: list[Path] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    stays_in_place: list[Path] = field(default_factory=list)


@dataclass
class MergeResult:
    """Outcome of a season merge into an existing destination season.

    Attributes:
        destination: Destination season directory.
        moves: (source, destination) pairs classified to move.
        skipped: Destination files skipped because they exist with identical size.
        collisions: Destination files with the same relative path but different size.
        errors: Failures or collision refusals; collisions abort before any write.
        notes: Human-readable plan notes, e.g. no backup is kept.
    """

    destination: Path
    moves: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)
    collisions: list[Path] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _season_dir(root: Path, season: int) -> Path:
    """Resolve a season directory, preferring the zero-padded spelling."""
    padded = root / f"Season {season:02d}"
    return padded if padded.is_dir() else root / f"Season {season}"


def _is_season_named(path: Path) -> bool:
    """Whether the path name looks like a season folder such as ``Season 02``."""
    name = path.name.lower()
    return name.startswith("season ") and name[7:].strip().isdigit()


def _is_artwork(rel: Path) -> bool:
    """Whether a path looks like a recognised artwork file."""
    return rel.stem.lower() in ARTWORK_STEMS and rel.suffix.lower() in IMAGE_SUFFIXES


def _is_inheritable(rel: Path) -> bool:
    """Whether a target file should be inherited by the candidate.

    Season-level inheritance covers artwork and NFO files at the same relative
    path inside the swapped folder.
    """
    return _is_artwork(rel) or rel.name.lower().endswith(".nfo")


def _inherit(
    src_root: Path,
    dst_root: Path,
    result: ReplaceResult,
    *,
    dry_run: bool,
) -> None:
    """Copy inheritable files missing from the candidate tree."""
    for src in sorted(src_root.rglob("*")):
        rel = src.relative_to(src_root)
        if not src.is_file() or not _is_inheritable(rel):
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


def _blocking_missing(source: Path, destination: Path) -> list[Path]:
    """Target files absent from the candidate that inheritance will not copy."""
    if not destination.is_dir():
        return []
    missing: list[Path] = []
    for path in sorted(destination.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(destination)
        if _is_inheritable(rel) or (source / rel).exists():
            continue
        missing.append(path)
    return missing


def _existing_ancestor(path: Path) -> Path:
    """Climb to the nearest existing path so its device can be inspected."""
    current = path
    while not current.exists() and current.parent != current:
        current = current.parent
    return current


def _stat_device(path: Path) -> int:
    """Return the ``st_dev`` of an existing path."""
    return os.stat(path).st_dev


def _anchor(path: Path) -> str:
    """Return the drive/root anchor of a path."""
    return path.resolve().anchor


def ensure_same_device(candidate: Path, destination: Path) -> None:
    """Refuse a deploy whose candidate and destination are not on one device.

    Rename is only atomic and valid within a device, so the candidate and
    destination must share ``st_dev``. A device mismatch with different
    drive/root anchors is a cross-volume move; a mismatch on the same anchor
    is ambiguous (Windows quirks) and refused too.

    Raises:
        ValueError: If the devices differ or the check is ambiguous.
    """
    candidate_probe = _existing_ancestor(candidate)
    destination_probe = _existing_ancestor(destination)
    candidate_dev = _stat_device(candidate_probe)
    destination_dev = _stat_device(destination_probe)
    if candidate_dev == destination_dev:
        return
    candidate_anchor = _anchor(candidate_probe)
    destination_anchor = _anchor(destination_probe)
    if candidate_anchor != destination_anchor:
        raise ValueError(
            f"Cross-device deploy refused: candidate {candidate} ({candidate_anchor}) and "
            f"destination {destination} ({destination_anchor}) are on different roots"
        )
    raise ValueError(
        f"Ambiguous device check refused: candidate {candidate} and destination {destination} "
        f"report different devices ({candidate_dev} vs {destination_dev}) on the same root "
        f"{candidate_anchor}"
    )


def _backup_path(destination: Path) -> Path:
    """Sibling backup path for a destination about to be replaced."""
    return destination.with_name(f"{destination.name}.backup-{datetime.now():%Y%m%d-%H%M%S}")


def _collect_stays_in_place(candidate_root: Path, source: Path, result: ReplaceResult) -> None:
    """Record candidate season folders other than the requested one."""
    requested = source.resolve()
    for child in sorted(candidate_root.iterdir()):
        if not child.is_dir() or not _is_season_named(child):
            continue
        if child.resolve() == requested:
            continue
        result.stays_in_place.append(child)
        result.notes.append(f"{child} stays in place (not moved)")


def replace_candidate(
    candidate_root: Path,
    target_root: Path,
    *,
    scope: Literal["series", "season"],
    season: int | None = None,
    dry_run: bool = False,
    delete: bool = False,
) -> ReplaceResult:
    """Promote a candidate show/season over the existing target.

    Missing NFO and artwork files at the same relative path inside the swapped
    tree are copied from the target into the candidate first, so the promoted
    tree keeps its metadata. The target is then renamed to a sibling backup and
    the candidate is renamed into its place. The backup is never deleted.

    Season scope never touches the target show root or inherits show-level
    metadata. When the destination season folder does not exist, season scope
    is a pure add: the candidate season folder is promoted directly into
    ``target_root/Season {n:02d}`` with no backup.

    Any other target file the candidate lacks would be lost, so that case is
    refused before any write unless ``delete`` is set. ``--delete`` deletes
    nothing; target-unique files are moved into the backup.

    Args:
        candidate_root: New show directory (or its parent for season scope).
        target_root: Existing show directory to replace.
        scope: 'series' swaps the whole show; 'season' swaps one season folder.
        season: Season number, required for 'season' scope.
        dry_run: If True, report planned work without touching the filesystem.
        delete: Allow a candidate that lacks target files. --delete deletes
            nothing; target-unique files are moved into the backup.

    Returns:
        Result with inherited files, backup path, missing files, final
        destination, notes and errors.

    Raises:
        ValueError: If a root is not a directory, the season input is invalid,
            or candidate and destination are not on the same device.
    """
    if not candidate_root.is_dir():
        raise ValueError(f"Candidate is not a directory: {candidate_root}")
    if not target_root.is_dir():
        raise ValueError(f"Target is not a directory: {target_root}")

    source: Path
    pure_add = False
    if scope == "season":
        if season is None or season < 0:
            raise ValueError("Season scope requires season >= 0")
        source = _season_dir(candidate_root, season)
        if not source.is_dir():
            raise ValueError(f"Candidate season directory missing: {source}")
        existing = _season_dir(target_root, season)
        if existing.is_dir():
            destination = existing
        else:
            destination = target_root / f"Season {season:02d}"
            pure_add = True
    elif scope == "series":
        source = candidate_root
        destination = target_root
    else:
        raise ValueError(f"Unknown scope: {scope}")

    ensure_same_device(source, destination)

    result = ReplaceResult(destination=destination)
    result.missing_files = _blocking_missing(source, destination)
    if result.missing_files and not delete:
        names = ", ".join(path.name for path in result.missing_files[:5])
        more = " ..." if len(result.missing_files) > 5 else ""
        result.errors.append(
            f"Candidate is missing {len(result.missing_files)} target file(s): {names}{more}; "
            "pass --delete to replace anyway (--delete deletes nothing; "
            "target-unique files are moved into the backup)"
        )
        return result
    if pure_add:
        result.notes.append(PURE_ADD_NOTE)
    else:
        _inherit(destination, source, result, dry_run=dry_run)
        if result.errors:
            return result

    if dry_run:
        if scope == "season":
            _collect_stays_in_place(candidate_root, source, result)
        if pure_add:
            return result
        result.backup = _backup_path(destination)
        return result

    if pure_add:
        try:
            source.rename(destination)
        except OSError as e:
            result.errors.append(f"Promote rename failed: {source} -> {destination}: {e}")
        return result

    backup = _backup_path(destination)
    result.backup = backup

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

    ensure_same_device(candidate_root, destination)

    result = ReplaceResult(destination=destination)
    if dry_run:
        return result

    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        candidate_root.rename(destination)
    except OSError as exc:
        result.errors.append(f"Promote rename failed: {candidate_root} -> {destination}: {exc}")
    return result


def merge_candidate(
    candidate_root: Path,
    target_root: Path,
    season: int,
    *,
    dry_run: bool = False,
) -> MergeResult:
    """Merge files the destination season lacks from a candidate season folder.

    Two-phase validate-then-execute: every source file is classified first.
    A collision (same relative path, different size) aborts before any write.
    Existing same-size files skip; missing files move. Nothing is backed up,
    deleted or overwritten.

    Raises:
        ValueError: If either root is missing, the season is invalid, the source
            season folder is missing, the destination season folder is missing
            (use ``deploy replace`` for a pure add), or the roots are on
            different devices.
    """
    if not candidate_root.is_dir():
        raise ValueError(f"Candidate is not a directory: {candidate_root}")
    if not target_root.is_dir():
        raise ValueError(f"Target is not a directory: {target_root}")
    if season < 0:
        raise ValueError("Season must be >= 0")
    source = _season_dir(candidate_root, season)
    if not source.is_dir():
        raise ValueError(f"Candidate season directory missing: {source}")
    destination = _season_dir(target_root, season)
    if not destination.is_dir():
        raise ValueError(
            f"Destination season directory missing: {destination}; "
            "use `deploy replace` for a pure add"
        )

    ensure_same_device(source, destination)

    result = MergeResult(destination=destination)
    result.notes.append(MERGE_NOTE)
    for src in sorted(source.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(source)
        dst = destination / rel
        if not dst.exists():
            result.moves.append((src, dst))
        elif dst.stat().st_size == src.stat().st_size:
            result.skipped.append(dst)
        else:
            result.collisions.append(dst)

    if result.collisions:
        names = ", ".join(
            str(path.relative_to(destination))
            for path in result.collisions[:MERGE_COLLISION_PREVIEW]
        )
        more = " ..." if len(result.collisions) > MERGE_COLLISION_PREVIEW else ""
        result.errors.append(
            f"Destination collision with different size ({len(result.collisions)}): "
            f"{names}{more}; merge aborted before any write"
        )
        return result

    if dry_run:
        return result

    for src, dst in result.moves:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
        except OSError as exc:
            result.errors.append(f"Merge move failed: {src} -> {dst}: {exc}")
    return result


def _backups_for(destination: Path) -> list[Path]:
    """Existing sibling backups for a destination path."""
    parent = destination.parent
    if not parent.is_dir():
        return []
    prefix = f"{destination.name}.backup-"
    return sorted(child for child in parent.iterdir() if child.name.startswith(prefix))


def _path_key(value: str | Path) -> str:
    """Normalized absolute path string for cross-platform history matching."""
    try:
        resolved = Path(value).expanduser().resolve(strict=False)
    except OSError, RuntimeError:
        resolved = Path(value)
    return os.path.normcase(str(resolved)).replace("\\", "/").rstrip("/")


def _same_or_nested_path(left: str, right: str) -> bool:
    """Whether two normalized path keys are equal or one contains the other."""
    left_key = _path_key(left)
    right_key = _path_key(right)
    return (
        left_key == right_key
        or left_key.startswith(right_key + "/")
        or right_key.startswith(left_key + "/")
    )


def _history_references_task(job_data: dict[str, Any], destination: Path, task: str) -> bool:
    """Whether the job history records ``task`` for this destination."""
    entries = job_data.get("history")
    if not isinstance(entries, list):
        return False
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if entry.get("task") != task:
            continue
        detail = entry.get("detail")
        if not isinstance(detail, str):
            continue
        recorded = (
            detail.split("promoted into ", 1)[1].strip() if "promoted into " in detail else detail
        )
        if recorded and _same_or_nested_path(recorded, str(destination)):
            return True
    return False


def _history_references_pure_add(job_data: dict[str, Any], destination: Path) -> bool:
    """Whether the job history records a pure add for this destination."""
    return _history_references_task(job_data, destination, "deploy_replace_pure_add")


def inspect_deploy_state(
    candidate_root: Path | str,
    destination_root: Path | str,
    *,
    job_data: dict[str, Any],
) -> dict[str, Any]:
    """Classify the filesystem state left by a deploy attempt.

    Detection never mutates anything; flags are data for the CLI to report and
    never prompt. The returned ``state`` is one of ``intact``, ``backed_up``,
    ``promoted``, ``promoted_pure_add`` or ``ambiguous``.
    """
    candidate = Path(candidate_root)
    destination = Path(destination_root)
    candidate_exists = candidate.exists()
    destination_exists = destination.exists()
    backups = _backups_for(destination)
    backup_exists = bool(backups)
    pure_add_history = _history_references_pure_add(job_data, destination)
    deploy_new_history = _history_references_task(job_data, destination, "deploy_new")
    gate_fields_ok = (
        job_state.STAGE_RANKS.get(str(job_data.get("stage")), -1) >= job_state.STAGE_RANKS["verify"]
        and job_data.get("verify_status") == "passed"
    )

    if destination_exists and not backup_exists and pure_add_history:
        state = "promoted_pure_add"
    elif destination_exists and not candidate_exists and not backup_exists and deploy_new_history:
        state = "promoted"
    elif destination_exists and not candidate_exists and not backup_exists and gate_fields_ok:
        state = "promoted_unrecorded"
    elif candidate_exists and destination_exists:
        state = "intact"
    elif candidate_exists and not destination_exists and backup_exists:
        state = "backed_up"
    elif destination_exists and not candidate_exists and backup_exists:
        state = "promoted"
    elif destination_exists and not candidate_exists and not backup_exists:
        state = "ambiguous"
    else:
        state = "ambiguous"

    return {
        "state": state,
        "candidate_root": str(candidate),
        "destination_root": str(destination),
        "candidate_exists": candidate_exists,
        "destination_exists": destination_exists,
        "backup_exists": backup_exists,
        "backups": [str(path) for path in backups],
        "pure_add_history": pure_add_history,
    }
