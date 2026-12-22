"""Movie placement that keeps artwork at the movie root and archives extras."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from media_curator.core.fileops import FileOps
from media_curator.core.media import is_subtitle_candidate, is_video
from media_curator.features.inspect import SubtitleState, subtitle_track_state
from media_curator.features.replace import ARTWORK_STEMS, IMAGE_SUFFIXES
from media_curator.features.staging import is_part_file, part_file_block_error
from media_curator.features.subtitles.naming import (
    normalized_subtitle_name_with_notes,
    pairs_with_stem,
)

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
    files whose destination already exists. ``subtitle_states`` is report-only
    three-state subtitle data per placed video.
    """

    files_placed: list[tuple[Path, Path]]
    extras: list[tuple[Path, Path]]
    errors: list[str]
    skipped: list[Path] = field(default_factory=list)
    subtitles_placed: list[tuple[Path, Path]] = field(default_factory=list)
    subtitles_unpaired: list[Path] = field(default_factory=list)
    subtitle_errors: list[str] = field(default_factory=list)
    movie_root: Path | None = None
    subtitle_states: list[tuple[Path, str]] = field(default_factory=list)
    subtitle_collisions: list[dict[str, object]] = field(default_factory=list)
    subtitle_locale_notes: list[dict[str, object]] = field(default_factory=list)
    extra_videos: list[str] = field(default_factory=list)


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


def existing_destination(destination: Path) -> Path | None:
    """Return an existing path matching ``destination`` with names case-folded."""
    if destination.exists():
        return destination
    parent = destination.parent
    if not parent.is_dir():
        return None
    folded = destination.name.casefold()
    for entry in sorted(parent.iterdir()):
        if entry.name.casefold() == folded:
            return entry
    return None


def partial_staging_errors(source_root: Path) -> list[str]:
    """Organize pre-flight errors for partial staging files left in the tree."""
    return [
        part_file_block_error(path.relative_to(source_root))
        for path in _files(source_root)
        if is_part_file(path)
    ]


def has_subtitle_sidecar(video: Path, subtitle_destinations: Sequence[Path] = ()) -> bool:
    """Whether a subtitle pairs with ``video`` beside it or in planned destinations."""
    if any(
        destination.parent == video.parent and pairs_with_stem(destination, video.stem)
        for destination in subtitle_destinations
    ):
        return True
    if not video.parent.is_dir():
        return False
    return any(
        entry.is_file() and is_subtitle_candidate(entry) and pairs_with_stem(entry, video.stem)
        for entry in video.parent.iterdir()
    )


_EMBEDDED_COUNT_PREFIX = "embedded streams: "


def _embedded_count(track: SubtitleState) -> int | None:
    value: object = getattr(track, "embedded_count", None)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    reason = track.reason
    if reason.startswith(_EMBEDDED_COUNT_PREFIX):
        try:
            return int(reason[len(_EMBEDDED_COUNT_PREFIX) :])
        except ValueError:
            return None
    return None


def subtitle_state_label(probe: Path, *, has_sidecar: bool) -> str:
    """Report-only subtitle label for one video.

    ``verified`` has subs confirmed, ``inferred`` has subs by filename tag,
    ``absent`` is verified sub-less, ``uninferable`` is a sub-less candidate.
    """
    if has_sidecar:
        return "verified"
    try:
        track = subtitle_track_state(probe)
    except Exception:
        return "uninferable"
    if track.state == "inferred":
        return "inferred"
    if track.state == "verified":
        count = _embedded_count(track)
        if count is not None:
            return "verified" if count > 0 else "absent"
    return "uninferable"


def _provided_subtitles(video: Path) -> list[Path]:
    """Torrent-native subtitles beside the main video; the ``subs`` tree is ignored."""
    if not video.parent.is_dir():
        return []
    return sorted(
        path for path in video.parent.iterdir() if path.is_file() and is_subtitle_candidate(path)
    )


def organize_movie(
    source_root: Path,
    library_root: Path,
    folder_name: str,
    *,
    dry_run: bool = False,
    place_subtitles: bool = True,
    main_video: str | None = None,
) -> MovieOrganizeResult:
    """Place one movie video into ``library_root/folder_name``.

    Exactly one video may exist in the source tree; its filename is preserved.
    Artwork moves to the movie root, other sidecar files move under ``EXTRA``.
    A partial staging file refuses the organize before anything moves.

    ``place_subtitles`` defaults to on: torrent-native subtitles beside the
    video move into the movie folder under ``<video stem>.<tokens>.<ext>`` with
    locale aliases applied and a lowercased extension. The ``subs`` tree stays
    untouched for the standalone ``task subtitles movie`` step. With it off no
    subtitle is touched or reported. Each placed video gets a report-only
    three-state subtitle label in ``subtitle_states``.

    ``main_video`` is required when the source tree holds several videos: the
    agent classifies the tree (tokens, runtime, user preference) and designates
    the main video by exact filename; every other video is archived under
    ``EXTRA``. With a single video the parameter is ignored.
    """
    error = folder_name_error(folder_name)
    if error is not None:
        return MovieOrganizeResult(files_placed=[], extras=[], errors=[error])

    source_root = source_root.resolve()
    library_root = library_root.resolve()
    part_errors = partial_staging_errors(source_root)
    if part_errors:
        return MovieOrganizeResult(files_placed=[], extras=[], errors=part_errors)

    files = _files(source_root)
    videos = [path for path in files if is_video(path)]
    if not videos:
        return MovieOrganizeResult(
            files_placed=[],
            extras=[],
            errors=["Expected exactly one video, no main video found"],
        )

    extra_videos: list[Path] = []
    if len(videos) == 1:
        video = videos[0]
    elif main_video is None:
        detail = ", ".join(f"{path.name} ({path.stat().st_size} bytes)" for path in videos)
        return MovieOrganizeResult(
            files_placed=[],
            extras=[],
            errors=[
                "Multiple videos found and no main video was designated: "
                f"{detail} — decide which is the main video (tokens, runtime, "
                "user preference) and pass it via --main-video; the other "
                "videos go to EXTRA"
            ],
        )
    else:
        matches = [path for path in videos if path.name == main_video]
        if len(matches) != 1:
            known = ", ".join(path.name for path in videos)
            return MovieOrganizeResult(
                files_placed=[],
                extras=[],
                errors=[
                    f"--main-video {main_video!r} does not match exactly one "
                    f"video in the source tree; videos present: {known}"
                ],
            )
        video = matches[0]
        extra_videos = [path for path in videos if path != video]

    movie_dir = library_root / folder_name
    destination_video = movie_dir / video.name
    result = MovieOrganizeResult(
        files_placed=[],
        extras=[],
        errors=[],
        movie_root=movie_dir,
        extra_videos=[path.name for path in extra_videos],
    )
    existing_video = existing_destination(destination_video)
    if existing_video is not None and not video.samefile(existing_video):
        result.errors.append(f"Destination conflict: {existing_video}")
        return result

    file_ops = FileOps(dry_run=dry_run, transfer_mode="move", logger=lambda _line: None)
    if existing_video is None:
        try:
            file_ops.move_file(video, destination_video)
        except OSError as exc:
            result.errors.append(f"{video.name}: {exc}")
            return result
    result.files_placed.append((video, destination_video))

    subtitles = _provided_subtitles(video) if place_subtitles else []
    paired: list[tuple[Path, str]] = []
    for subtitle in subtitles:
        if not pairs_with_stem(subtitle, video.stem):
            result.subtitles_unpaired.append(subtitle)
            continue
        name, notes = normalized_subtitle_name_with_notes(
            subtitle, video.stem, original_language=None
        )
        paired.append((subtitle, name))
        for note in notes:
            entry = {"video": destination_video, "note": note}
            if entry not in result.subtitle_locale_notes:
                result.subtitle_locale_notes.append(entry)
    sources_by_name: dict[str, list[Path]] = {}
    for subtitle, name in paired:
        sources_by_name.setdefault(name, []).append(subtitle)
    result.subtitle_collisions.extend(
        {
            "video": destination_video,
            "sources": list(sources),
            "normalized": name,
        }
        for name, sources in sorted(sources_by_name.items())
        if len(sources) > 1
    )
    claimed: set[str] = set()
    for subtitle, name in paired:
        if name in claimed:
            result.skipped.append(subtitle)
            continue
        claimed.add(name)
        destination = movie_dir / name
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
        if not place_subtitles and is_subtitle_candidate(path):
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

    probe = destination_video if destination_video.is_file() else video
    sidecar = has_subtitle_sidecar(
        destination_video, [destination for _source, destination in result.subtitles_placed]
    )
    result.subtitle_states.append(
        (destination_video, subtitle_state_label(probe, has_sidecar=sidecar))
    )
    return result
