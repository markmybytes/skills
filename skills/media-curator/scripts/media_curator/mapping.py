"""Validated episode mapping input for deterministic media operations."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class MappingError(ValueError):
    """Raised when an episode mapping is invalid."""


@dataclass(frozen=True)
class SeriesIdentity:
    """Identity of the series being organized."""

    title: str
    year: int | None = None
    tmdb_id: int | None = None
    tvdb_id: int | None = None
    anilist_id: int | None = None
    original_language: str | None = None


@dataclass(frozen=True)
class EpisodeMapping:
    """Explicit identity for one video file."""

    file: str
    season: int
    episode: int
    title: str
    tmdb_episode_id: int | None = None
    episode_end: int | None = None


@dataclass(frozen=True)
class EpisodeMap:
    """A complete series-to-file episode mapping."""

    series: SeriesIdentity
    episodes: tuple[EpisodeMapping, ...]


def _nonempty_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MappingError(f"{field} must be a non-empty string")
    return value.strip()


def _nonnegative_int(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise MappingError(f"{field} must be a non-negative integer")
    return value


def _optional_positive_int(value: object, field: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value <= 0:
        raise MappingError(f"{field} must be a positive integer or null")
    return value


def _optional_nonnegative_int(value: object, field: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise MappingError(f"{field} must be a non-negative integer or null")
    return value


def _optional_language(value: object, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[a-z]{2}", value):
        raise MappingError(f"{field} must be a two-letter lowercase ISO 639-1 code or null")
    return value


def _relative_file(value: object) -> str:
    file_name = _nonempty_string(value, "episode.file")
    path = Path(file_name)
    if (
        file_name.startswith(("/", "\\"))
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in file_name
        or "\x00" in file_name
    ):
        raise MappingError("episode.file must be a safe relative path")
    return file_name


def _series_from_dict(value: object) -> SeriesIdentity:
    if not isinstance(value, dict):
        raise MappingError("series must be an object")

    return SeriesIdentity(
        title=_nonempty_string(value.get("title"), "series.title"),
        year=_optional_positive_int(value.get("year"), "series.year"),
        tmdb_id=_optional_positive_int(value.get("tmdb_id"), "series.tmdb_id"),
        tvdb_id=_optional_positive_int(value.get("tvdb_id"), "series.tvdb_id"),
        anilist_id=_optional_positive_int(value.get("anilist_id"), "series.anilist_id"),
        original_language=_optional_language(
            value.get("original_language"), "series.original_language"
        ),
    )


def _episode_from_dict(value: object, index: int) -> EpisodeMapping:
    if not isinstance(value, dict):
        raise MappingError(f"episodes[{index}] must be an object")

    episode = _nonnegative_int(value.get("episode"), f"episodes[{index}].episode")
    episode_end = _optional_nonnegative_int(
        value.get("episode_end"), f"episodes[{index}].episode_end"
    )
    if episode_end is not None and episode_end < episode:
        raise MappingError(f"episodes[{index}].episode_end must be >= episode")
    return EpisodeMapping(
        file=_relative_file(value.get("file")),
        season=_nonnegative_int(value.get("season"), f"episodes[{index}].season"),
        episode=episode,
        title=_nonempty_string(value.get("title"), f"episodes[{index}].title"),
        tmdb_episode_id=_optional_positive_int(
            value.get("tmdb_episode_id"), f"episodes[{index}].tmdb_episode_id"
        ),
        episode_end=episode_end,
    )


def from_dict(value: object) -> EpisodeMap:
    """Validate and convert a decoded JSON object into an episode map."""
    if not isinstance(value, dict):
        raise MappingError("episode map must be an object")

    raw_episodes = value.get("episodes")
    if not isinstance(raw_episodes, list) or not raw_episodes:
        raise MappingError("episodes must be a non-empty array")

    episodes = tuple(_episode_from_dict(item, index) for index, item in enumerate(raw_episodes))
    files = [episode.file for episode in episodes]
    if len(files) != len(set(files)):
        raise MappingError("episode.file values must be unique")

    basenames = [Path(episode.file).name for episode in episodes]
    if len(basenames) != len(set(basenames)):
        raise MappingError("episode file basenames must be unique")

    numbers = [(episode.season, episode.episode) for episode in episodes]
    if len(numbers) != len(set(numbers)):
        raise MappingError("season/episode pairs must be unique")

    ranges = [
        (
            episode.season,
            episode.episode,
            episode.episode if episode.episode_end is None else episode.episode_end,
        )
        for episode in episodes
    ]
    for i, (season_a, start_a, end_a) in enumerate(ranges):
        for season_b, start_b, end_b in ranges[i + 1 :]:
            if season_a == season_b and start_a <= end_b and start_b <= end_a:
                raise MappingError("episode ranges must not overlap")

    return EpisodeMap(series=_series_from_dict(value.get("series")), episodes=episodes)


def load(path: Path) -> EpisodeMap:
    """Load and validate an episode map from JSON."""
    try:
        value: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MappingError(f"cannot read episode map {path}: {exc}") from exc
    return from_dict(value)


def to_dict(episode_map: EpisodeMap) -> dict[str, object]:
    """Convert an episode map to a JSON-serializable object."""
    series = episode_map.series
    series_dict: dict[str, object] = {"title": series.title}
    episodes: list[dict[str, object]] = []

    for key, value in (
        ("year", series.year),
        ("tmdb_id", series.tmdb_id),
        ("tvdb_id", series.tvdb_id),
        ("anilist_id", series.anilist_id),
        ("original_language", series.original_language),
    ):
        if value is not None:
            series_dict[key] = value

    for episode in episode_map.episodes:
        episode_dict: dict[str, object] = {
            "file": episode.file,
            "season": episode.season,
            "episode": episode.episode,
        }
        if episode.episode_end is not None:
            episode_dict["episode_end"] = episode.episode_end
        episode_dict["title"] = episode.title
        if episode.tmdb_episode_id is not None:
            episode_dict["tmdb_episode_id"] = episode.tmdb_episode_id
        episodes.append(episode_dict)

    return {"series": series_dict, "episodes": episodes}
