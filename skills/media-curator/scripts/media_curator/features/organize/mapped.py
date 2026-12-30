"""Mapping-aware media placement into a Jellyfin library."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from media_curator.classification import MediaRole, classify_extension, probe_role
from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle_candidate, is_video
from media_curator.features.nfo.api import MappedNFOResult, write_episode_nfo
from media_curator.features.organize.movie import (
    EXTRA_DIR,
    existing_destination,
    has_subtitle_sidecar,
    is_artwork,
    partial_staging_errors,
    subtitle_state_label,
    under_subs,
)
from media_curator.features.subtitles.mapped import (
    MappedSubtitleResult,
    place_episode_subtitles,
)
from media_curator.features.subtitles.naming import pairs_with_stem
from media_curator.mapping import EpisodeMap, EpisodeMapping, SeriesIdentity

type TransferMode = Literal["move", "hardlink", "copy"]


@dataclass(frozen=True)
class MappedOrganizeResult:
    """Result of mapping-aware media placement.

    ``already_placed`` holds episodes whose source is gone but whose destination
    video exists (crash repair). ``subtitle_states`` is report-only subtitle
    label data per placed video.
    """

    files_placed: list[tuple[Path, Path]]
    subtitles: MappedSubtitleResult
    nfos: MappedNFOResult
    errors: list[str]
    extras: list[tuple[Path, Path]] = field(default_factory=list)
    series_root: Path | None = None
    already_placed: list[tuple[Path, Path]] = field(default_factory=list)
    subtitle_states: list[tuple[Path, str]] = field(default_factory=list)
    subtitle_collisions: list[dict[str, object]] = field(default_factory=list)
    subtitle_locale_notes: list[dict[str, object]] = field(default_factory=list)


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


def _series_original_language(episode_map: EpisodeMap) -> str | None:
    value: object = getattr(episode_map.series, "original_language", None)
    return value if isinstance(value, str) and value else None


def series_directory_name(series: SeriesIdentity) -> str:
    """Build the canonical series directory name."""
    title = _safe_component(series.title)
    if series.year is not None:
        title = f"{title} ({series.year})"
    if series.tmdb_id is not None:
        title = f"{title} [tmdbid-{series.tmdb_id}]"
    return title


def _unmapped_video_errors(source_root: Path, episode_map: EpisodeMap) -> list[str]:
    """Refuse staging trees holding videos outside the episode map (fail-closed)."""
    mapped = {(source_root / episode.file).resolve() for episode in episode_map.episodes}
    unmapped = [
        path.relative_to(source_root).as_posix()
        for path in sorted(source_root.rglob("*"))
        if path.is_file() and is_video(path) and path.resolve() not in mapped
    ]
    if not unmapped:
        return []
    return [
        f"Unmapped video blocks organize: {', '.join(unmapped)}. "
        "Add every video to the episode map or remove it from staging; "
        "only mapped videos are touched."
    ]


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
) -> tuple[list[_PlacedEpisode], list[_PlacedEpisode], list[str]]:
    planned: list[_PlacedEpisode] = []
    already_placed: list[_PlacedEpisode] = []
    errors: list[str] = []
    series_dir = library_root / series_directory_name(episode_map.series)
    claimed: dict[tuple[str, str], Path] = {}

    for episode in episode_map.episodes:
        source = (source_root / episode.file).resolve()
        try:
            source.relative_to(source_root)
        except ValueError:
            errors.append(f"Mapped file escapes source root: {episode.file}")
            continue

        destination = series_dir / f"Season {episode.season:02d}" / source.name
        key = (str(destination.parent).casefold(), destination.name.casefold())
        if key in claimed:
            errors.append(f"Destination conflict: {claimed[key]}")
            continue
        existing = existing_destination(destination)
        if not source.is_file():
            if existing is None:
                errors.append(f"Mapped video does not exist: {episode.file}")
            elif existing.is_file():
                claimed[key] = existing
                already_placed.append(
                    _PlacedEpisode(source=source, destination=existing, episode=episode)
                )
            else:
                errors.append(f"Destination conflict: {existing}")
            continue

        try:
            _validate_video(source)
        except (OSError, ValueError) as exc:
            errors.append(f"{episode.file}: {exc}")
            continue

        if existing is not None:
            if not source.samefile(existing):
                errors.append(f"Destination conflict: {existing}")
                continue
            destination = existing
        claimed[key] = destination
        planned.append(_PlacedEpisode(source=source, destination=destination, episode=episode))

    return planned, already_placed, errors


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


def _episode_subtitle_state(
    item: _PlacedEpisode,
    subtitle_destinations: list[Path],
) -> tuple[Path, str]:
    sidecar = has_subtitle_sidecar(item.destination, subtitle_destinations)
    probe = item.destination if item.destination.is_file() else item.source
    return item.destination, subtitle_state_label(probe, has_sidecar=sidecar)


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
    subtitle task; paired subtitles are never swept either way.
    """
    file_ops = FileOps(dry_run=dry_run, transfer_mode="move", logger=lambda _line: None)
    excluded = {item.source for item in placed}
    excluded.update(source for source, _destination in subtitles_placed)
    episode_nfos = {
        item.source.with_suffix(".nfo"): item.destination.with_suffix(".nfo") for item in placed
    }
    stems_by_parent: dict[Path, set[str]] = {}
    for item in placed:
        stems_by_parent.setdefault(item.source.parent, set()).add(item.source.stem)

    extras: list[tuple[Path, Path]] = []
    errors: list[str] = []
    for path in sorted(source_root.rglob("*")):
        if not path.is_file() or path in excluded:
            continue
        relative = path.relative_to(source_root)
        if under_subs(relative):
            continue
        if exclude_subtitles and is_subtitle_candidate(path):
            continue
        if is_subtitle_candidate(path) and any(
            pairs_with_stem(path, stem) for stem in stems_by_parent.get(path.parent, ())
        ):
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
    place_subtitles: bool = True,
) -> MappedOrganizeResult:
    """Place mapped episodes and authoritative NFO files.

    A partial staging file refuses the organize before anything moves.
    ``generate_nfo=False`` skips only NFO placement. ``place_subtitles``
    defaults to on: torrent-native subtitles beside their mapped video move
    beside it with locale aliases applied. The ``subs`` tree stays untouched
    for the standalone ``task subtitles series`` step. An episode whose source
    is gone but whose destination video exists is repaired instead of failed:
    its NFO and staged subtitles are still placed. Each placed video gets a
    report-only subtitle label in ``subtitle_states``.
    """
    source_root = source_root.resolve()
    library_root = library_root.resolve()
    series_dir = library_root / series_directory_name(episode_map.series)
    original_language = _series_original_language(episode_map)
    subtitles = MappedSubtitleResult(placed=[], errors=[])
    nfos = MappedNFOResult(created=[], updated=[], skipped=[], errors=[])
    part_errors = partial_staging_errors(source_root)
    if part_errors:
        return MappedOrganizeResult(
            files_placed=[],
            subtitles=subtitles,
            nfos=nfos,
            errors=part_errors,
            series_root=series_dir,
        )

    unmapped_errors = _unmapped_video_errors(source_root, episode_map)
    if unmapped_errors:
        return MappedOrganizeResult(
            files_placed=[],
            subtitles=subtitles,
            nfos=nfos,
            errors=unmapped_errors,
            series_root=series_dir,
        )

    planned, already_placed, errors = _plan_episodes(source_root, library_root, episode_map)
    if errors:
        return MappedOrganizeResult(
            files_placed=[],
            subtitles=subtitles,
            nfos=nfos,
            errors=errors,
            series_root=series_dir,
        )

    file_ops = FileOps(dry_run=dry_run, transfer_mode=transfer_mode, logger=lambda _line: None)
    files_placed: list[tuple[Path, Path]] = []
    placed: list[_PlacedEpisode] = []
    repaired_pairs: list[tuple[Path, Path]] = []
    subtitle_states: list[tuple[Path, str]] = []
    collisions: list[dict[str, object]] = []
    locale_notes: list[dict[str, object]] = []

    for item in planned:
        try:
            if not item.destination.exists():
                file_ops.move_file(item.source, item.destination)
            files_placed.append((item.source, item.destination))
            subtitle_destinations: list[Path] = []
            if place_subtitles:
                subtitle_result = place_episode_subtitles(
                    item.source,
                    item.destination,
                    dry_run=dry_run,
                    transfer_mode=transfer_mode,
                    original_language=original_language,
                )
                subtitles.placed.extend(subtitle_result.placed)
                subtitles.errors.extend(subtitle_result.errors)
                subtitles.unpaired.extend(subtitle_result.unpaired)
                collisions.extend(subtitle_result.subtitle_collisions)
                locale_notes.extend(subtitle_result.subtitle_locale_notes)
                subtitle_destinations = [
                    destination for _source, destination in subtitle_result.placed
                ]
            placed.append(item)
            subtitle_states.append(_episode_subtitle_state(item, subtitle_destinations))
        except (OSError, ValueError) as exc:
            errors.append(f"{item.episode.file}: {exc}")

    for item in already_placed:
        repaired_pairs.append((item.source, item.destination))
        subtitle_destinations = []
        if place_subtitles and item.source.parent.is_dir():
            try:
                subtitle_result = place_episode_subtitles(
                    item.source,
                    item.destination,
                    dry_run=dry_run,
                    transfer_mode=transfer_mode,
                    original_language=original_language,
                )
                subtitles.placed.extend(subtitle_result.placed)
                subtitles.errors.extend(subtitle_result.errors)
                subtitles.unpaired.extend(subtitle_result.unpaired)
                collisions.extend(subtitle_result.subtitle_collisions)
                locale_notes.extend(subtitle_result.subtitle_locale_notes)
                subtitle_destinations = [
                    destination for _source, destination in subtitle_result.placed
                ]
            except (OSError, ValueError) as exc:
                errors.append(f"{item.episode.file}: {exc}")
        subtitle_states.append(_episode_subtitle_state(item, subtitle_destinations))

    extras, extra_errors = _archive_extras(
        source_root,
        series_dir,
        placed + already_placed,
        subtitles.placed,
        dry_run=dry_run,
        exclude_subtitles=not place_subtitles,
    )
    errors.extend(extra_errors)

    for item in (placed + already_placed) if generate_nfo else []:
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
        already_placed=repaired_pairs,
        subtitle_states=subtitle_states,
        subtitle_collisions=collisions,
        subtitle_locale_notes=locale_notes,
    )
