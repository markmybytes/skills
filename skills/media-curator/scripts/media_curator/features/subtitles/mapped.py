"""Placement of subtitle sidecars next to mapped videos."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle
from media_curator.features.subtitles.api import SubtitleService
from media_curator.features.subtitles.locale import LocaleMapper

type TransferMode = Literal["move", "hardlink", "copy"]


@dataclass
class MappedSubtitleResult:
    """Result of subtitle sidecar placement."""

    placed: list[tuple[Path, Path]]
    errors: list[str]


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
