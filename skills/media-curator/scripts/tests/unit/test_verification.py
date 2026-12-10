"""Tests for mapped library verification."""

from __future__ import annotations

from pathlib import Path

from media_curator.features.organize.mapped import organize_mapped_series, series_directory_name
from media_curator.mapping import from_dict
from media_curator.verification import verify_mapped_library


def _episode_map() -> object:
    return {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [
            {
                "file": "Show - 01.mkv",
                "season": 2,
                "episode": 3,
                "title": "Episode",
                "tmdb_episode_id": 456,
            }
        ],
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
