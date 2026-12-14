"""Movie placement that keeps artwork at the movie root and archives extras."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle, is_video
from media_curator.features.replace import ARTWORK_STEMS, IMAGE_SUFFIXES
from media_curator.features.subtitles.naming import normalized_subtitle_name, pairs_with_stem

SUBS_DIR = "subs"
EXTRA_DIR = "EXTRA"
_RESERVED_CHARS = frozenset('<>:"|?*')
_SEPARATORS = frozenset({"/", "\\"})
_DEVICE_NAMES = (
    frozenset({"CON", "PRN", "AUX", "NUL"})
    | {f"COM{index}" for index in range(1, 10)}
    | {f"LPT{index}" for index in range(1, 10)}
)


@dataclass(frozen=True)
class MovieOrganizeResult:
    """Result of movie placement.

    ``skipped`` holds source files left in place: unconsumed ``subs`` files and
    files whose destination already exists.
    """

    files_placed: list[tuple[Path, Path]]
    extras: list[tuple[Path, Path]]
    errors: list[str]
    skipped: list[Path] = field(default_factory=list)
    subtitles_placed: list[tuple[Path, Path]] = field(default_factory=list)
    subtitles_unpaired: list[Path] = field(default_factory=list)
    subtitle_errors: list[str] = field(default_factory=list)
    movie_root: Path | None = None


def is_artwork(path: Path) -> bool:
    """Whether a file is Jellyfin artwork (poster/fanart/... image)."""
    return path.stem.lower() in ARTWORK_STEMS and path.suffix.lower() in IMAGE_SUFFIXES


def under_subs(relative: Path) -> bool:
    """Whether a source-relative path sits inside a ``subs`` directory."""
    return any(part.lower() == SUBS_DIR for part in relative.parts[:-1])


def folder_name_error(folder_name: str) -> str | None:
    """Return an error message unless the name is one safe path component."""
    if not folder_name.strip() or folder_name in {".", ".."}:
        return f"Invalid movie folder name: {folder_name!r}"
    if folder_name != folder_name.rstrip(" ."):
        return f"Invalid movie folder name: {folder_name!r}"
    if folder_name.split(".")[0].upper() in _DEVICE_NAMES:
        return f"Invalid movie folder name: {folder_name!r}"
    if "\x00" in folder_name or any(
        char in _RESERVED_CHARS or char in _SEPARATORS for char in folder_name
    ):
        return f"Invalid movie folder name: {folder_name!r}"
    return None


def _files(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*") if path.is_file())


def _provided_subtitles(source_root: Path, video: Path) -> list[Path]:
    """Subtitles offered in ``subs`` or next to the main video."""
    found: set[Path] = set()
    for directory in (video.parent, source_root / SUBS_DIR):
        if directory.is_dir():
            found.update(
                path for path in directory.iterdir() if path.is_file() and is_subtitle(path)
            )
    return sorted(found)


def organize_movie(
    source_root: Path,
    library_root: Path,
    folder_name: str,
    *,
    dry_run: bool = False,
    place_subtitles: bool = False,
) -> MovieOrganizeResult:
    """Place one movie video into ``library_root/folder_name``.

    Exactly one video may exist in the source tree; its filename is preserved.
    Artwork moves to the movie root, other sidecar files move under ``EXTRA``.

    ``place_subtitles`` defaults to off: subtitles belong to the standalone
    ``task subtitles movie`` step. With it off no subtitle is touched or
    reported, and every subtitle under the source tree is left out of the
    extras sweep so that step still finds it. With ``True``, subtitles in
    ``subs`` or beside the video are paired by filename stem, then moved into
    the movie folder under ``<video stem>.<tokens>.<ext>`` with locale aliases
    applied and a lowercased extension.
    """
    error = folder_name_error(folder_name)
    if error is not None:
        return MovieOrganizeResult(files_placed=[], extras=[], errors=[error])

    source_root = source_root.resolve()
    library_root = library_root.resolve()
    files = _files(source_root)
    videos = [path for path in files if is_video(path)]
    if len(videos) != 1:
        detail = "no main video found" if not videos else f"{len(videos)} videos found"
        return MovieOrganizeResult(
            files_placed=[], extras=[], errors=[f"Expected exactly one video, {detail}"]
        )

    movie_dir = library_root / folder_name
    video = videos[0]
    destination_video = movie_dir / video.name
    result = MovieOrganizeResult(files_placed=[], extras=[], errors=[], movie_root=movie_dir)
    if destination_video.exists() and not video.samefile(destination_video):
        result.errors.append(f"Destination conflict: {destination_video}")
        return result

    file_ops = FileOps(dry_run=dry_run, transfer_mode="move", logger=lambda _line: None)
    if not destination_video.exists():
        try:
            file_ops.move_file(video, destination_video)
        except OSError as exc:
            result.errors.append(f"{video.name}: {exc}")
            return result
    result.files_placed.append((video, destination_video))

    subtitles = _provided_subtitles(source_root, video) if place_subtitles else []
    for subtitle in subtitles:
        if not pairs_with_stem(subtitle, video.stem):
            result.subtitles_unpaired.append(subtitle)
            continue
        destination = movie_dir / normalized_subtitle_name(subtitle, video.stem)
        if destination.exists() and not subtitle.samefile(destination):
            result.subtitle_errors.append(f"Subtitle destination conflict: {destination}")
            continue
        try:
            if not destination.exists():
                file_ops.move_file(subtitle, destination)
            result.subtitles_placed.append((subtitle, destination))
        except OSError as exc:
            result.subtitle_errors.append(f"{subtitle.name}: {exc}")

    for path in files:
        if path == video or path in subtitles:
            continue
        if not place_subtitles and is_subtitle(path):
            continue
        relative = path.relative_to(source_root)
        if under_subs(relative):
            result.skipped.append(path)
            continue
        destination = (
            movie_dir / path.name if is_artwork(path) else movie_dir / EXTRA_DIR / relative
        )
        if destination.exists():
            result.skipped.append(path)
            continue
        try:
            file_ops.move_file(path, destination)
            result.extras.append((path, destination))
        except OSError as exc:
            result.errors.append(f"{relative}: {exc}")

    return result
