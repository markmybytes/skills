"""Placement of subtitle sidecars next to mapped videos."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle
from media_curator.features.organize.movie import under_subs
from media_curator.features.subtitles.naming import normalized_subtitle_name, pairs_with_stem
from media_curator.mapping import EpisodeMap

type TransferMode = Literal["move", "hardlink", "copy"]


@dataclass
class MappedSubtitleResult:
    """Result of subtitle sidecar placement."""

    placed: list[tuple[Path, Path]]
    errors: list[str]
    skipped: list[Path] = field(default_factory=list)
    unpaired: list[Path] = field(default_factory=list)


def place_episode_subtitles(
    source_video: Path,
    destination_video: Path,
    *,
    dry_run: bool = False,
    transfer_mode: TransferMode = "move",
) -> MappedSubtitleResult:
    """Place subtitles beside one source video stem, normalized by locale tag.

    The source video itself need not still exist: the staging parent directory
    is scanned for subtitle sidecars matching its stem, which lets organize
    repair an already placed episode.
    """
    file_ops = FileOps(
        dry_run=dry_run,
        transfer_mode=transfer_mode,
        logger=lambda _line: None,
    )
    placed: list[tuple[Path, Path]] = []
    errors: list[str] = []
    if not source_video.parent.is_dir():
        return MappedSubtitleResult(placed=placed, errors=errors)

    for subtitle in sorted(source_video.parent.iterdir()):
        if not subtitle.is_file() or not is_subtitle(subtitle):
            continue
        if not pairs_with_stem(subtitle, source_video.stem):
            continue

        name = normalized_subtitle_name(subtitle, source_video.stem)
        destination = destination_video.parent / name
        try:
            if destination.exists() and not subtitle.samefile(destination):
                errors.append(f"Subtitle destination conflict: {destination}")
                continue
            if not destination.exists():
                file_ops.move_file(subtitle, destination)
            placed.append((subtitle, destination))
        except OSError as exc:
            errors.append(f"{subtitle.name}: {exc}")

    return MappedSubtitleResult(placed=placed, errors=errors)


def place_staged_subtitles(
    staging_root: Path,
    candidate_root: Path,
    episode_map: EpisodeMap,
    *,
    dry_run: bool = False,
) -> MappedSubtitleResult:
    """Move staged subtitles beside their mapped videos.

    Every subtitle under ``staging_root`` is considered. A subtitle pairs when
    its file name starts with the source video stem followed by ``.``, ``_`` or
    `` -``. A ``subs`` copy wins over a same-named file elsewhere: the loser
    stays in place and is reported in ``skipped``. Unpaired subtitles stay in
    place and are reported in ``unpaired``.
    """
    from media_curator.features.organize.mapped import series_directory_name

    file_ops = FileOps(dry_run=dry_run, transfer_mode="move", logger=lambda _line: None)
    result = MappedSubtitleResult(placed=[], errors=[])
    subtitles = sorted(
        path for path in staging_root.rglob("*") if path.is_file() and is_subtitle(path)
    )
    subtitles.sort(key=lambda path: not under_subs(path.relative_to(staging_root)))
    paired: set[Path] = set()
    duplicates: set[Path] = set()
    claimed: dict[tuple[str, str], Path] = {}
    series_dir = candidate_root / series_directory_name(episode_map.series)

    for episode in episode_map.episodes:
        source_video = staging_root / episode.file
        destination_video = series_dir / f"Season {episode.season:02d}" / source_video.name
        for subtitle in subtitles:
            if subtitle in paired or not pairs_with_stem(subtitle, source_video.stem):
                continue
            name = normalized_subtitle_name(subtitle, source_video.stem)
            if (source_video.stem, name) in claimed:
                duplicates.add(subtitle)
                result.skipped.append(subtitle)
                continue
            claimed[(source_video.stem, name)] = subtitle
            paired.add(subtitle)
            destination = destination_video.parent / name
            try:
                if destination.exists() and not subtitle.samefile(destination):
                    result.errors.append(f"Subtitle destination conflict: {destination}")
                    continue
                if destination.exists():
                    result.skipped.append(destination)
                    continue
                file_ops.move_file(subtitle, destination)
                result.placed.append((subtitle, destination))
            except OSError as exc:
                result.errors.append(f"{subtitle.name}: {exc}")

    result.unpaired = [
        subtitle for subtitle in subtitles if subtitle not in paired and subtitle not in duplicates
    ]
    return result
