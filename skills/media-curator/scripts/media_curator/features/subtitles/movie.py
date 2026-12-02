"""Placement of staged subtitles beside an already organized movie video."""

from __future__ import annotations

from pathlib import Path

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle, is_video
from media_curator.features.organize.movie import folder_name_error, under_subs
from media_curator.features.subtitles.mapped import MappedSubtitleResult
from media_curator.features.subtitles.naming import normalized_subtitle_name, pairs_with_stem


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
        path for path in staging_root.rglob("*") if path.is_file() and is_subtitle(path)
    )
    subtitles.sort(key=lambda path: not under_subs(path.relative_to(staging_root)))
    claimed: set[str] = set()
    for subtitle in subtitles:
        if not pairs_with_stem(subtitle, video.stem):
            continue
        name = normalized_subtitle_name(subtitle, video.stem)
        if name in claimed:
            result.skipped.append(subtitle)
            continue
        claimed.add(name)
        destination = movie_dir / name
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
        subtitle for subtitle in subtitles if not pairs_with_stem(subtitle, video.stem)
    ]
    return result
