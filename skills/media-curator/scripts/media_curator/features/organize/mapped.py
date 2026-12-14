"""Mapping-aware media placement into a Jellyfin library."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from media_curator.classification import MediaRole, classify_extension, probe_role
from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle
from media_curator.features.nfo.api import MappedNFOResult, write_episode_nfo
from media_curator.features.organize.movie import EXTRA_DIR, is_artwork, under_subs
from media_curator.features.subtitles.mapped import (
    MappedSubtitleResult,
    place_episode_subtitles,
)
from media_curator.mapping import EpisodeMap, EpisodeMapping, SeriesIdentity

type TransferMode = Literal["move", "hardlink", "copy"]


@dataclass(frozen=True)
class MappedOrganizeResult:
    """Result of mapping-aware media placement."""

    files_placed: list[tuple[Path, Path]]
    subtitles: MappedSubtitleResult
    nfos: MappedNFOResult
    errors: list[str]
    extras: list[tuple[Path, Path]] = field(default_factory=list)
    series_root: Path | None = None


@dataclass(frozen=True)
class _PlacedEpisode:
    source: Path
    destination: Path
    episode: EpisodeMapping


def _safe_component(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    if not cleaned:
        raise ValueError("series title produces an empty path component")
    return cleaned


def series_directory_name(series: SeriesIdentity) -> str:
    """Build the canonical series directory name."""
    title = _safe_component(series.title)
    if series.year is not None:
        title = f"{title} ({series.year})"
    if series.tmdb_id is not None:
        title = f"{title} [tmdbid-{series.tmdb_id}]"
    return title


def _validate_video(source: Path) -> None:
    classification = classify_extension(source)
    if classification.role is MediaRole.UNKNOWN:
        if probe_role(source) is not MediaRole.VIDEO:
            raise ValueError(f"mapped file is not a video: {source.name}")
    elif classification.role is not MediaRole.VIDEO:
        raise ValueError(f"mapped file is not a video: {source.name}")


def _plan_episodes(
    source_root: Path,
    library_root: Path,
    episode_map: EpisodeMap,
) -> tuple[list[_PlacedEpisode], list[str]]:
    planned: list[_PlacedEpisode] = []
    errors: list[str] = []
    series_dir = library_root / series_directory_name(episode_map.series)

    for episode in episode_map.episodes:
        source = (source_root / episode.file).resolve()
        try:
            source.relative_to(source_root)
        except ValueError:
            errors.append(f"Mapped file escapes source root: {episode.file}")
            continue

        if not source.is_file():
            errors.append(f"Mapped video does not exist: {episode.file}")
            continue

        try:
            _validate_video(source)
        except (OSError, ValueError) as exc:
            errors.append(f"{episode.file}: {exc}")
            continue

        destination = series_dir / f"Season {episode.season:02d}" / source.name
        if destination.exists() and not source.samefile(destination):
            errors.append(f"Destination conflict: {destination}")
            continue
        planned.append(_PlacedEpisode(source=source, destination=destination, episode=episode))

    return planned, errors


def _record_nfo_action(
    result: MappedNFOResult,
    video: Path,
    action: Literal["created", "updated", "skipped"],
) -> None:
    nfo = video.with_suffix(".nfo")
    if action == "created":
        result.created.append(nfo)
    elif action == "updated":
        result.updated.append(nfo)
    else:
        result.skipped.append(nfo)


def _place_nfo(
    video: Path,
    episode: EpisodeMapping,
    *,
    dry_run: bool,
    force: bool,
) -> Literal["created", "updated", "skipped"]:
    """Write an episode NFO, predicting the action without touching disk on dry run."""
    if dry_run:
        nfo = video.with_suffix(".nfo")
        if nfo.exists() and not force:
            return "skipped"
        return "updated" if nfo.exists() else "created"
    return write_episode_nfo(video, episode, dry_run=dry_run, force=force)


def _archive_extras(
    source_root: Path,
    series_dir: Path,
    placed: list[_PlacedEpisode],
    subtitles_placed: list[tuple[Path, Path]],
    *,
    dry_run: bool,
    exclude_subtitles: bool = False,
) -> tuple[list[tuple[Path, Path]], list[str]]:
    """Move leftover source files into the series tree.

    Artwork lands at the series root, existing episode NFOs beside their
    placed video, and everything else under ``EXTRA``. ``subs`` trees and
    files already handled by the placement stages are left alone. With
    ``exclude_subtitles`` every subtitle stays in place for the standalone
    subtitle task.
    """
    file_ops = FileOps(dry_run=dry_run, transfer_mode="move", logger=lambda _line: None)
    excluded = {item.source for item in placed}
    excluded.update(source for source, _destination in subtitles_placed)
    episode_nfos = {
        item.source.with_suffix(".nfo"): item.destination.with_suffix(".nfo") for item in placed
    }

    extras: list[tuple[Path, Path]] = []
    errors: list[str] = []
    for path in sorted(source_root.rglob("*")):
        if not path.is_file() or path in excluded:
            continue
        relative = path.relative_to(source_root)
        if under_subs(relative):
            continue
        if exclude_subtitles and is_subtitle(path):
            continue
        if is_artwork(path):
            destination = series_dir / path.name
        elif path in episode_nfos:
            destination = episode_nfos[path]
        else:
            destination = series_dir / EXTRA_DIR / relative
        if destination.exists():
            continue
        try:
            file_ops.move_file(path, destination)
            extras.append((path, destination))
        except OSError as exc:
            errors.append(f"{relative}: {exc}")

    return extras, errors


def organize_mapped_series(
    source_root: Path,
    library_root: Path,
    episode_map: EpisodeMap,
    *,
    dry_run: bool = False,
    transfer_mode: TransferMode = "move",
    force_nfo: bool = False,
    generate_nfo: bool = True,
    place_subtitles: bool = False,
) -> MappedOrganizeResult:
    """Place mapped episodes and authoritative NFO files.

    ``generate_nfo=False`` skips only NFO placement. ``place_subtitles``
    defaults to off: subtitles belong to the standalone ``task subtitles
    series`` step, and every subtitle under ``source_root`` stays out of the
    extras sweep so that step still finds it. Passing ``True`` places episode
    subtitles beside their video for direct library use.
    """
    source_root = source_root.resolve()
    library_root = library_root.resolve()
    series_dir = library_root / series_directory_name(episode_map.series)
    planned, errors = _plan_episodes(source_root, library_root, episode_map)
    subtitles = MappedSubtitleResult(placed=[], errors=[])
    if errors:
        return MappedOrganizeResult(
            files_placed=[],
            subtitles=subtitles,
            nfos=MappedNFOResult([], [], [], []),
            errors=errors,
            series_root=series_dir,
        )

    file_ops = FileOps(dry_run=dry_run, transfer_mode=transfer_mode, logger=lambda _line: None)
    files_placed: list[tuple[Path, Path]] = []
    nfos = MappedNFOResult(created=[], updated=[], skipped=[], errors=[])

    placed: list[_PlacedEpisode] = []
    for item in planned:
        try:
            if not item.destination.exists():
                file_ops.move_file(item.source, item.destination)
            files_placed.append((item.source, item.destination))

            if place_subtitles:
                subtitle_result = place_episode_subtitles(
                    item.source,
                    item.destination,
                    dry_run=dry_run,
                    transfer_mode=transfer_mode,
                )
                subtitles.placed.extend(subtitle_result.placed)
                subtitles.errors.extend(subtitle_result.errors)
            placed.append(item)
        except (OSError, ValueError) as exc:
            errors.append(f"{item.episode.file}: {exc}")

    extras, extra_errors = _archive_extras(
        source_root,
        series_dir,
        placed,
        subtitles.placed,
        dry_run=dry_run,
        exclude_subtitles=not place_subtitles,
    )
    errors.extend(extra_errors)

    for item in placed if generate_nfo else []:
        try:
            action = _place_nfo(item.destination, item.episode, dry_run=dry_run, force=force_nfo)
            _record_nfo_action(nfos, item.destination, action)
        except (OSError, ValueError) as exc:
            errors.append(f"{item.episode.file}: {exc}")

    errors.extend(subtitles.errors)
    return MappedOrganizeResult(
        files_placed=files_placed,
        subtitles=subtitles,
        nfos=nfos,
        errors=errors,
        extras=extras,
        series_root=series_dir,
    )
