"""Placement of staged subtitles beside an already organized movie video."""

from __future__ import annotations

from pathlib import Path

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle_candidate, is_video
from media_curator.features.organize.movie import folder_name_error, under_subs
from media_curator.features.subtitles.mapped import (
    MappedSubtitleResult,
    _group_units,
    _normalized_unit_names,
    _place_unit,
    _record_collision,
    _record_locale_notes,
)
from media_curator.features.subtitles.naming import pairs_with_stem


def place_movie_subtitles(
    staging_root: Path,
    library_root: Path,
    folder_name: str,
    *,
    dry_run: bool = False,
) -> MappedSubtitleResult:
    """Move staged subtitles beside one already placed movie video.

    ``folder_name`` is validated and ``library_root/folder_name`` must hold
    exactly one top-level video. Every subtitle under ``staging_root`` pairs by
    filename stem and lands beside that video as ``<video stem>.<tokens>.<ext>``
    with locale aliases applied. A ``subs`` copy wins over a same-named file
    elsewhere: the loser stays in place and is reported in ``skipped``, as does
    an already placed destination. Conflicts never overwrite.
    """
    error = folder_name_error(folder_name)
    if error is not None:
        return MappedSubtitleResult(placed=[], errors=[error])

    staging_root = staging_root.resolve()
    movie_dir = library_root.resolve() / folder_name
    if not movie_dir.is_dir():
        return MappedSubtitleResult(placed=[], errors=[f"Missing movie folder: {movie_dir}"])
    videos = [path for path in sorted(movie_dir.iterdir()) if path.is_file() and is_video(path)]
    if len(videos) != 1:
        detail = "no main video found" if not videos else f"{len(videos)} videos found"
        return MappedSubtitleResult(placed=[], errors=[f"Expected exactly one video, {detail}"])

    video = videos[0]
    file_ops = FileOps(dry_run=dry_run, transfer_mode="move", logger=lambda _line: None)
    result = MappedSubtitleResult(placed=[], errors=[])
    subtitles = sorted(
        path for path in staging_root.rglob("*") if path.is_file() and is_subtitle_candidate(path)
    )
    subtitles.sort(key=lambda path: not under_subs(path.relative_to(staging_root)))
    units, _lone = _group_units(subtitles)
    handled: set[Path] = set()
    claimed: dict[tuple[str, ...], tuple[Path, ...]] = {}
    for unit in units:
        if not pairs_with_stem(unit.paths[0], video.stem):
            continue
        names, notes = _normalized_unit_names(unit, video.stem, None)
        _record_locale_notes(result, video, notes)
        handled.update(unit.paths)
        if names in claimed:
            _record_collision(
                result,
                video=video,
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
            destination_dir=movie_dir,
            names=names,
            result=result,
        )

    result.unpaired = [subtitle for subtitle in subtitles if subtitle not in handled]
    return result
