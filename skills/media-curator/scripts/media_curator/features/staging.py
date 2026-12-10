"""Copy qBittorrent downloads into a staging directory, leaving sources in place.

Staging is a plain copy (``shutil.copy2``) so the torrent keeps seeding. Nothing
is ever deleted or overwritten at the destination, and no size/checksum check is
performed: verification is a later stage's job.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .. import campaign


@dataclass
class StageResult:
    """Outcome of a staging copy.

    Attributes:
        placed: (source, destination) pairs copied, or that a dry run would copy.
        skipped: (source, destination) pairs where the destination already exists.
        errors: Human-readable failure messages; any entry means the stage failed.
    """

    placed: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: list[tuple[Path, Path]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def stage_copy(
    source: Path,
    staging_root: Path,
    *,
    dry_run: bool = False,
    campaign_path: Path | None = None,
) -> StageResult:
    """Copy ``source`` into ``staging_root``.

    A file source lands at ``staging_root/source.name``. A directory source has
    its contents copied into ``staging_root`` with relative paths preserved.
    Existing destinations are skipped, never overwritten; the source is never
    modified. Symlinks are never followed: a symlinked source is rejected and
    symlinks inside a directory are reported as errors and left uncopied.

    Args:
        source: Torrent content: a file or a directory tree.
        staging_root: Destination staging directory.
        dry_run: If True, report the plan without writing anything.
        campaign_path: Optional campaign JSON advanced to ``stage`` on success. Only
            ``stage`` and ``agent_content_path`` are written; bound roots are kept.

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

    for src, dst in pairs:
        if dst.exists():
            result.skipped.append((src, dst))
            continue
        try:
            if not dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            result.placed.append((src, dst))
        except OSError as exc:
            result.errors.append(f"Failed to copy {src} -> {dst}: {exc}")

    if campaign_path is not None and not dry_run and not result.errors:
        campaign.set_stage(campaign_path, "stage")
        campaign.update(campaign_path, agent_content_path=str(src_root))

    return result
