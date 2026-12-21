"""Public API for NFO file generation."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from xml.sax.saxutils import escape

from ...core.fileops import FileOps
from ...mapping import EpisodeMap, EpisodeMapping


@dataclass
class NFOConfig:
    """Configuration for sequential NFO generation."""

    season: int
    episode_start: int = 1
    episode_overrides: dict[int, int] | None = None
    dry_run: bool = False


@dataclass
class NFOResult:
    """Result of sequential NFO generation."""

    created: list[Path]
    skipped: list[Path]
    errors: list[str]


@dataclass
class MappedNFOResult:
    """Result of NFO generation from an explicit episode map."""

    created: list[Path]
    updated: list[Path]
    skipped: list[Path]
    errors: list[str]


def generate_nfo_content(
    title: str,
    season: int,
    episode: int,
    *,
    tmdb_episode_id: int | None = None,
    episode_end: int | None = None,
) -> str:
    """Generate escaped Kodi episode NFO content."""
    unique_id = (
        f'<uniqueid type="tmdb">{tmdb_episode_id}</uniqueid>' if tmdb_episode_id is not None else ""
    )
    episode_end_tag = (
        f"<episodenumberend>{episode_end}</episodenumberend>" if episode_end is not None else ""
    )
    return (
        '<?xml version="1.0" encoding="utf-8" standalone="yes"?>'
        "<episodedetails>"
        f"<title>{escape(title)}</title>"
        f"<episode>{episode}</episode>"
        f"{episode_end_tag}"
        f"<season>{season}</season>"
        f"{unique_id}"
        "</episodedetails>"
    )


def generate_episode_nfos(
    videos: list[Path],
    config: NFOConfig,
) -> NFOResult:
    """Generate NFO files using sequential episode numbering."""
    fops = FileOps(dry_run=config.dry_run)
    created: list[Path] = []
    skipped: list[Path] = []
    errors: list[str] = []
    episode_overrides = config.episode_overrides or {}
    defaults = {path: index + config.episode_start for index, path in enumerate(videos)}

    for index, video in enumerate(videos, start=1):
        try:
            episode = episode_overrides.get(index, defaults[video])
            nfo_path = video.with_suffix(".nfo")
            if nfo_path.exists():
                skipped.append(nfo_path)
                continue

            content = generate_nfo_content(
                title=video.stem,
                season=config.season,
                episode=episode,
            )
            fops.write_text_if_absent(nfo_path, content, label="[NFO]")
            created.append(nfo_path)
        except Exception as exc:
            errors.append(f"Error creating NFO for {video}: {exc}")

    return NFOResult(created=created, skipped=skipped, errors=errors)


def _write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as handle:
            handle.write(content)
            temp_path = Path(handle.name)
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def write_episode_nfo(
    video: Path,
    episode: EpisodeMapping,
    *,
    dry_run: bool = False,
    force: bool = False,
) -> Literal["created", "updated", "skipped"]:
    """Write one episode NFO and report the action taken."""
    if not video.is_file():
        raise FileNotFoundError(video)

    nfo_path = video.with_suffix(".nfo")
    exists = nfo_path.exists()
    if exists and not force:
        return "skipped"

    content = generate_nfo_content(
        title=episode.title,
        season=episode.season,
        episode=episode.episode,
        tmdb_episode_id=episode.tmdb_episode_id,
        episode_end=episode.episode_end,
    )
    if not dry_run:
        _write_atomic(nfo_path, content)
    return "updated" if exists else "created"


def generate_mapped_episode_nfos(
    root: Path,
    episode_map: EpisodeMap,
    *,
    dry_run: bool = False,
    force: bool = False,
) -> MappedNFOResult:
    """Generate one authoritative NFO per mapped video file."""
    root = root.resolve()
    created: list[Path] = []
    updated: list[Path] = []
    skipped: list[Path] = []
    errors: list[str] = []

    for episode in episode_map.episodes:
        video = (root / episode.file).resolve()
        nfo_path = video.with_suffix(".nfo")
        try:
            video.relative_to(root)
            action = write_episode_nfo(video, episode, dry_run=dry_run, force=force)
        except (OSError, ValueError) as exc:
            errors.append(f"{episode.file}: {exc}")
            continue

        if action == "created":
            created.append(nfo_path)
        elif action == "updated":
            updated.append(nfo_path)
        else:
            skipped.append(nfo_path)

    return MappedNFOResult(
        created=created,
        updated=updated,
        skipped=skipped,
        errors=errors,
    )
