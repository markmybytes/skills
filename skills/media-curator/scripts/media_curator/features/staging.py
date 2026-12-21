"""Copy qBittorrent downloads into a staging directory, leaving sources in place.

Staging is a plain copy (``shutil.copy2``) so the torrent keeps seeding. Each
file is written to ``<final>.part`` and atomically renamed into place; nothing
at the destination is ever overwritten and no checksum check is performed:
verification is a later stage's job.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .. import job

PART_SUFFIX = ".part"


def is_part_file(path: Path) -> bool:
    """Return whether ``path`` is a staging temporary part file."""
    return Path(path).name.endswith(PART_SUFFIX)


def part_file_block_error(relative: Path) -> str:
    """Explain why a leftover ``*.part`` blocks organize and how to unblock it."""
    name = relative.as_posix()
    return (
        f"Partial staging file blocks organize: {name}. Treated as an interrupted "
        "staging transfer; inspect it, then delete it or rename it explicitly if it is "
        "a legitimately named file."
    )


@dataclass
class StageResult:
    """Outcome of a staging copy.

    Attributes:
        placed: (source, destination) pairs copied, or that a dry run would copy.
        skipped: (source, destination) pairs where an identical-size destination exists.
        errors: Human-readable failure messages; any entry means the stage failed.
    """

    placed: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: list[tuple[Path, Path]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _existing_ancestor(path: Path) -> Path:
    """Return ``path`` or its nearest existing ancestor for disk usage queries."""
    current = path
    while not current.exists() and current.parent != current:
        current = current.parent
    return current


def _collision_errors(pairs: list[tuple[Path, Path]], dst_root: Path) -> list[str]:
    """Report planned destinations that collide case-insensitively with each other or disk."""
    errors: list[str] = []
    seen: dict[str, Path] = {}
    for _src, dst in pairs:
        key = str(dst).casefold()
        previous = seen.get(key)
        if previous is not None:
            errors.append(f"Destination case-fold collision: {previous} and {dst}")
        else:
            seen[key] = dst

    if dst_root.exists():
        existing = {str(path).casefold(): path for path in dst_root.rglob("*") if path.is_file()}
        for _src, dst in pairs:
            existing_path = existing.get(str(dst).casefold())
            if existing_path is not None and str(existing_path) != str(dst):
                errors.append(
                    f"Destination case-fold collision with existing file: {dst} vs {existing_path}"
                )
    return errors


def stage_copy(
    source: Path,
    staging_root: Path,
    *,
    dry_run: bool = False,
    job_path: Path | None = None,
) -> StageResult:
    """Copy ``source`` into ``staging_root``.

    A file source lands at ``staging_root/source.name``. A directory source has
    its contents copied into ``staging_root`` with relative paths preserved.
    Each file is copied to ``<destination>.part`` then atomically replaced into
    place. An existing destination with the same size is skipped; a different
    size is an error and is never overwritten. Leftover ``.part`` files are
    deleted and re-copied. Symlinks are never followed: a symlinked source is
    rejected and symlinks inside a directory are reported as errors and left
    uncopied.

    Pre-flight checks run before any copy: planned destinations may not
    case-fold collide (using Unicode ``str.casefold()``) with each other or an
    existing destination file, and the destination volume must have at least the
    total source size free.

    Args:
        source: Torrent content: a file or a directory tree.
        staging_root: Destination staging directory.
        dry_run: If True, report the plan without writing anything.
        job_path: Optional job JSON advanced to ``stage`` on success. Only
            ``stage`` and ``source_path`` are written; bound roots are kept.

    Returns:
        Result object with placed, skipped and error lists.
    """
    src_root = Path(source)
    dst_root = Path(staging_root)
    result = StageResult()

    if src_root.is_symlink():
        result.errors.append(f"Symlink source not staged: {src_root}")
        return result

    if not src_root.exists():
        result.errors.append(f"Source not found: {src_root}")
        return result

    pairs: list[tuple[Path, Path]] = []
    if src_root.is_dir():
        for path in sorted(src_root.rglob("*")):
            # rglob does not descend into symlinked directories; report the entry itself.
            if path.is_symlink():
                result.errors.append(f"Symlink not staged: {path}")
                continue
            if path.is_file():
                pairs.append((path, dst_root / path.relative_to(src_root)))
    else:
        pairs = [(src_root, dst_root / src_root.name)]

    collisions = _collision_errors(pairs, dst_root)
    if collisions:
        result.errors.extend(collisions)
        return result

    to_copy: list[tuple[Path, Path]] = []
    for src, dst in pairs:
        if dst.exists():
            src_size = src.stat().st_size
            dst_size = dst.stat().st_size
            if src_size == dst_size:
                result.skipped.append((src, dst))
            else:
                result.errors.append(
                    f"Destination exists with different size: {dst} "
                    f"(source {src_size}, destination {dst_size})"
                )
            continue
        to_copy.append((src, dst))

    if to_copy:
        total = sum(src.stat().st_size for src, _ in to_copy)
        free = shutil.disk_usage(_existing_ancestor(dst_root)).free
        if free < total:
            result.errors.append(
                f"Insufficient disk space at {dst_root}: need {total} bytes, {free} free"
            )
            return result

    for src, dst in to_copy:
        part = dst.with_name(dst.name + PART_SUFFIX)
        try:
            if not dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                part.unlink(missing_ok=True)
                shutil.copy2(src, part)
                os.replace(part, dst)
            result.placed.append((src, dst))
        except OSError as exc:
            if not dry_run:
                part.unlink(missing_ok=True)
            result.errors.append(f"Failed to copy {src} -> {dst}: {exc}")

    if job_path is not None and not dry_run and not result.errors:
        job.set_stage(job_path, "stage")
        job.update(job_path, source_path=str(src_root))

    return result
