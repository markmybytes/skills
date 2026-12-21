"""Placement of subtitle sidecars next to mapped videos."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle_candidate
from media_curator.features.organize.movie import under_subs
from media_curator.features.subtitles.naming import (
    VOBSUB_EXTENSIONS,
    normalized_subtitle_name_with_notes,
    pairs_with_stem,
)
from media_curator.mapping import EpisodeMap

type TransferMode = Literal["move", "hardlink", "copy"]


@dataclass
class MappedSubtitleResult:
    """Result of subtitle sidecar placement."""

    placed: list[tuple[Path, Path]]
    errors: list[str]
    skipped: list[Path] = field(default_factory=list)
    unpaired: list[Path] = field(default_factory=list)
    subtitle_collisions: list[dict[str, object]] = field(default_factory=list)
    subtitle_locale_notes: list[dict[str, object]] = field(default_factory=list)


@dataclass(frozen=True)
class _SubtitleUnit:
    """One placement unit: a single subtitle or a same-stem .idx/.sub pair."""

    paths: tuple[Path, ...]


def _group_units(paths: list[Path]) -> tuple[list[_SubtitleUnit], list[Path]]:
    """Group same-stem .idx/.sub pairs; return units in input order plus lone files."""
    order = {path: index for index, path in enumerate(paths)}
    vobsub_groups: dict[tuple[Path, str], dict[str, Path]] = {}
    units: list[_SubtitleUnit] = []
    for path in paths:
        suffix = path.suffix.lower()
        if suffix in VOBSUB_EXTENSIONS:
            key = (path.parent, path.stem.casefold())
            vobsub_groups.setdefault(key, {})[suffix] = path
        else:
            units.append(_SubtitleUnit((path,)))
    lone: list[Path] = []
    for ext_map in vobsub_groups.values():
        if all(ext in ext_map for ext in VOBSUB_EXTENSIONS):
            pair = tuple(sorted(ext_map.values(), key=lambda path: path.suffix.lower()))
            units.append(_SubtitleUnit(pair))
        else:
            lone.extend(ext_map.values())
    units.sort(key=lambda unit: min(order[path] for path in unit.paths))
    lone.sort(key=lambda path: order[path])
    return units, lone


def _normalized_unit_names(
    unit: _SubtitleUnit, video_stem: str, original_language: str | None
) -> tuple[tuple[str, ...], list[str]]:
    results = [
        normalized_subtitle_name_with_notes(path, video_stem, original_language)
        for path in unit.paths
    ]
    return tuple(name for name, _notes in results), results[0][1]


def _record_locale_notes(result: MappedSubtitleResult, video: Path, notes: list[str]) -> None:
    for note in notes:
        entry = {"video": video, "note": note}
        if entry not in result.subtitle_locale_notes:
            result.subtitle_locale_notes.append(entry)


def _record_collision(
    result: MappedSubtitleResult,
    *,
    video: Path,
    previous: tuple[Path, ...],
    current: _SubtitleUnit,
    normalized: str,
) -> None:
    for entry in result.subtitle_collisions:
        if entry["video"] == video and entry["normalized"] == normalized:
            sources = entry["sources"]
            if isinstance(sources, list):
                entry["sources"] = [*sources, *current.paths]
            return
    result.subtitle_collisions.append(
        {
            "video": video,
            "sources": [*previous, *current.paths],
            "normalized": normalized,
        }
    )


def _place_unit(
    file_ops: FileOps,
    unit: _SubtitleUnit,
    *,
    destination_dir: Path,
    names: tuple[str, ...],
    result: MappedSubtitleResult,
) -> None:
    destinations = [destination_dir / name for name in names]
    for src, dest in zip(unit.paths, destinations, strict=True):
        if dest.exists() and not src.samefile(dest):
            result.errors.append(f"Subtitle destination conflict: {dest}")
            return
    existing = [
        dest
        for src, dest in zip(unit.paths, destinations, strict=True)
        if dest.exists() and src.samefile(dest)
    ]
    if existing:
        result.skipped.extend(existing)
        return
    for src, dest in zip(unit.paths, destinations, strict=True):
        try:
            file_ops.move_file(src, dest)
        except OSError as exc:
            result.errors.append(f"{src.name}: {exc}")
            return
        result.placed.append((src, dest))


def place_episode_subtitles(
    source_video: Path,
    destination_video: Path,
    *,
    dry_run: bool = False,
    transfer_mode: TransferMode = "move",
    original_language: str | None = None,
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

    candidates = sorted(
        path
        for path in source_video.parent.iterdir()
        if path.is_file() and is_subtitle_candidate(path)
    )
    units, lone = _group_units(candidates)
    result = MappedSubtitleResult(placed=placed, errors=errors, unpaired=list(lone))
    claimed: dict[tuple[str, ...], tuple[Path, ...]] = {}
    for unit in units:
        if not pairs_with_stem(unit.paths[0], source_video.stem):
            continue
        names, notes = _normalized_unit_names(unit, source_video.stem, original_language)
        _record_locale_notes(result, destination_video, notes)
        if names in claimed:
            _record_collision(
                result,
                video=destination_video,
                previous=claimed[names],
                current=unit,
                normalized=names[0],
            )
            result.skipped.extend(unit.paths)
            continue
        claimed[names] = unit.paths
        _place_unit(
            file_ops,
            unit,
            destination_dir=destination_video.parent,
            names=names,
            result=result,
        )

    return result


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
        path for path in staging_root.rglob("*") if path.is_file() and is_subtitle_candidate(path)
    )
    subtitles.sort(key=lambda path: not under_subs(path.relative_to(staging_root)))
    units, _lone = _group_units(subtitles)
    handled: set[Path] = set()
    claimed: dict[tuple[Path, tuple[str, ...]], tuple[Path, ...]] = {}
    series_dir = candidate_root / series_directory_name(episode_map.series)
    original_language = episode_map.series.original_language

    for episode in episode_map.episodes:
        source_video = staging_root / episode.file
        destination_video = series_dir / f"Season {episode.season:02d}" / source_video.name
        for unit in units:
            if any(path in handled for path in unit.paths):
                continue
            if not pairs_with_stem(unit.paths[0], source_video.stem):
                continue
            names, notes = _normalized_unit_names(unit, source_video.stem, original_language)
            _record_locale_notes(result, destination_video, notes)
            key = (destination_video, names)
            handled.update(unit.paths)
            if key in claimed:
                _record_collision(
                    result,
                    video=destination_video,
                    previous=claimed[key],
                    current=unit,
                    normalized=names[0],
                )
                result.skipped.extend(unit.paths)
                continue
            claimed[key] = unit.paths
            _place_unit(
                file_ops,
                unit,
                destination_dir=destination_video.parent,
                names=names,
                result=result,
            )

    result.unpaired = [subtitle for subtitle in subtitles if subtitle not in handled]
    return result
