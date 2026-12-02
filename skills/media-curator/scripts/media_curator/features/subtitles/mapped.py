"""Placement of subtitle sidecars next to mapped videos."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle
from media_curator.features.subtitles.api import SubtitleService
from media_curator.features.subtitles.locale import LocaleMapper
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
    transfer_mode: TransferMode = "hardlink",
) -> MappedSubtitleResult:
    """Place subtitles that pair with one source video."""
    file_ops = FileOps(
        dry_run=dry_run,
        transfer_mode=transfer_mode,
        logger=lambda _line: None,
    )
    service = SubtitleService(LocaleMapper([], []), file_ops)
    placed: list[tuple[Path, Path]] = []
    errors: list[str] = []

    for subtitle in sorted(source_video.parent.iterdir()):
        if not subtitle.is_file() or not is_subtitle(subtitle):
            continue
        if not service.pairs_with(subtitle, source_video):
            continue

        destination = (
            destination_video.parent / service.normalized_target(subtitle, source_video).name
        )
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


def _pairs_with_stem(subtitle: Path, video_stem: str) -> bool:
    return subtitle.name.startswith((f"{video_stem}.", f"{video_stem}_", f"{video_stem} -"))


_LOCALE_ALIASES = {
    "chs": "zh-CN",
    "sc": "zh-CN",
    "zh-cn": "zh-CN",
    "cht": "zh-Hant",
    "tc": "zh-Hant",
    "zh-tw": "zh-Hant",
    "zh-hk": "zh-Hant",
    "eng": "en",
    "jpn": "ja",
}


def _normalized_name(subtitle: Path, video_stem: str) -> str:
    suffix = subtitle.stem[len(video_stem) :].lstrip(" ._-")
    tokens = [_LOCALE_ALIASES.get(token.lower(), token) for token in suffix.split(".") if token]
    stem = ".".join((video_stem, *tokens))
    return f"{stem}{subtitle.suffix.lower()}"


def place_staged_subtitles(
    staging_root: Path,
    candidate_root: Path,
    episode_map: EpisodeMap,
    *,
    dry_run: bool = False,
) -> MappedSubtitleResult:
    """Move subtitles from ``<staging>/subs`` beside their mapped videos.

    A subtitle pairs when its file name starts with the source video stem
    followed by ``.``, ``_`` or `` -``. Unpaired subtitles stay in place and
    are reported in ``unpaired``.
    """
    from media_curator.features.organize.mapped import series_directory_name

    file_ops = FileOps(dry_run=dry_run, transfer_mode="move", logger=lambda _line: None)
    result = MappedSubtitleResult(placed=[], errors=[])
    subs_dir = staging_root / "subs"
    subtitles = (
        sorted(path for path in subs_dir.iterdir() if path.is_file() and is_subtitle(path))
        if subs_dir.is_dir()
        else []
    )
    paired: set[Path] = set()
    series_dir = candidate_root / series_directory_name(episode_map.series)

    for episode in episode_map.episodes:
        source_video = staging_root / episode.file
        destination_video = series_dir / f"Season {episode.season:02d}" / source_video.name
        for subtitle in subtitles:
            if subtitle in paired or not _pairs_with_stem(subtitle, source_video.stem):
                continue
            paired.add(subtitle)
            destination = destination_video.parent / _normalized_name(subtitle, source_video.stem)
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

    result.unpaired = [subtitle for subtitle in subtitles if subtitle not in paired]
    return result
