"""Tests for mapped library verification."""

from __future__ import annotations

from pathlib import Path

from media_curator.features.organize.mapped import organize_mapped_series, series_directory_name
from media_curator.mapping import from_dict
from media_curator.verification import verify_mapped_library


def _episode_map(episode_end: int | None = None) -> object:
    episode: dict[str, object] = {
        "file": "Show - 01.mkv",
        "season": 2,
        "episode": 3,
        "title": "Episode",
        "tmdb_episode_id": 456,
    }
    if episode_end is not None:
        episode["episode_end"] = episode_end
    return {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [episode],
    }


def test_verify_organized_library(tmp_path: Path) -> None:
    source = tmp_path / "downloads"
    library = tmp_path / "library"
    source.mkdir()
    (source / "Show - 01.mkv").write_bytes(b"media")
    episode_map = from_dict(_episode_map())
    organize_mapped_series(source, library, episode_map, transfer_mode="move")
    candidate = library / series_directory_name(episode_map.series)

    result = verify_mapped_library(candidate, episode_map)

    assert result.errors == []
    assert len(result.checked) == 1


def test_verify_detects_written_nfo_numbers(tmp_path: Path) -> None:
    source = tmp_path / "downloads"
    library = tmp_path / "library"
    source.mkdir()
    (source / "Show - 01.mkv").write_bytes(b"media")
    episode_map = from_dict(_episode_map())
    organize_mapped_series(source, library, episode_map, transfer_mode="move")
    nfo = library / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.nfo"
    nfo.write_text(
        "<episodedetails><title>Episode</title><season>2</season>"
        '<episode>99</episode><uniqueid type="tmdb">456</uniqueid></episodedetails>',
        encoding="utf-8",
    )

    candidate = library / series_directory_name(episode_map.series)
    result = verify_mapped_library(candidate, episode_map)

    assert any("episode='99'" in error for error in result.errors)


def _write_nfo(candidate: Path, body: str) -> None:
    season = candidate / "Season 02"
    season.mkdir(parents=True, exist_ok=True)
    (season / "Show - 01.mkv").write_bytes(b"media")
    (season / "Show - 01.nfo").write_text(body, encoding="utf-8")


def _nfo(*, episode_end: str | None = None) -> str:
    end_tag = "" if episode_end is None else f"<episodenumberend>{episode_end}</episodenumberend>"
    return (
        "<episodedetails><title>Episode</title><season>2</season>"
        f"<episode>3</episode>{end_tag}"
        '<uniqueid type="tmdb">456</uniqueid></episodedetails>'
    )


def test_verify_accepts_matching_episode_end(tmp_path: Path) -> None:
    episode_map = from_dict(_episode_map(episode_end=4))
    candidate = tmp_path / "Show (2026) [tmdbid-123]"
    _write_nfo(candidate, _nfo(episode_end="4"))

    result = verify_mapped_library(candidate, episode_map)

    assert result.errors == []


def test_verify_rejects_mismatched_episode_end(tmp_path: Path) -> None:
    episode_map = from_dict(_episode_map(episode_end=4))
    candidate = tmp_path / "Show (2026) [tmdbid-123]"
    _write_nfo(candidate, _nfo(episode_end="5"))

    result = verify_mapped_library(candidate, episode_map)

    assert any("episodenumberend=5" in error for error in result.errors)


def test_verify_rejects_missing_episode_end_tag(tmp_path: Path) -> None:
    episode_map = from_dict(_episode_map(episode_end=4))
    candidate = tmp_path / "Show (2026) [tmdbid-123]"
    _write_nfo(candidate, _nfo())

    result = verify_mapped_library(candidate, episode_map)

    assert any("episodenumberend missing" in error for error in result.errors)


def test_verify_rejects_non_integer_episode_end_tag(tmp_path: Path) -> None:
    episode_map = from_dict(_episode_map(episode_end=4))
    candidate = tmp_path / "Show (2026) [tmdbid-123]"
    _write_nfo(candidate, _nfo(episode_end="four"))

    result = verify_mapped_library(candidate, episode_map)

    assert any("expected integer" in error for error in result.errors)


def test_verify_rejects_unexpected_episode_end_tag(tmp_path: Path) -> None:
    episode_map = from_dict(_episode_map())
    candidate = tmp_path / "Show (2026) [tmdbid-123]"
    _write_nfo(candidate, _nfo(episode_end="4"))

    result = verify_mapped_library(candidate, episode_map)

    assert any("expected no tag" in error for error in result.errors)
