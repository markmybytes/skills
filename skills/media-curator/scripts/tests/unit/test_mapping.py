"""Episode mapping validation tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from media_curator.mapping import MappingError, from_dict, load, to_dict


def _valid_map() -> dict[str, object]:
    return {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [
            {"file": "Show - 01.mkv", "season": 1, "episode": 1, "title": "One"},
            {"file": "Show - SP01.mkv", "season": 0, "episode": 2, "title": "Special"},
        ],
    }


def test_valid_map_round_trip() -> None:
    episode_map = from_dict(_valid_map())

    assert episode_map.series.title == "Show"
    assert episode_map.episodes[1].season == 0
    assert to_dict(episode_map) == _valid_map()


def test_load_json(tmp_path: Path) -> None:
    path = tmp_path / "episode-map.json"
    path.write_text(json.dumps(_valid_map()), encoding="utf-8")

    assert load(path).series.tmdb_id == 123


def test_duplicate_episode_number_rejected() -> None:
    value = _valid_map()
    value["episodes"][1] = {  # type: ignore[index]
        "file": "Show - SP01.mkv",
        "season": 1,
        "episode": 1,
        "title": "Duplicate",
    }

    with pytest.raises(MappingError, match="season/episode pairs must be unique"):
        from_dict(value)


def test_absolute_file_rejected() -> None:
    value = _valid_map()
    value["episodes"][0] = {  # type: ignore[index]
        "file": "/outside/Show.mkv",
        "season": 1,
        "episode": 1,
        "title": "One",
    }

    with pytest.raises(MappingError, match="safe relative path"):
        from_dict(value)


def test_duplicate_basename_rejected() -> None:
    value = _valid_map()
    value["episodes"][1] = {  # type: ignore[index]
        "file": "nested/Show - 01.mkv",
        "season": 0,
        "episode": 2,
        "title": "Duplicate basename",
    }

    with pytest.raises(MappingError, match="basenames must be unique"):
        from_dict(value)


def test_blank_title_rejected() -> None:
    value = _valid_map()
    value["episodes"][0] = {  # type: ignore[index]
        "file": "Show - 01.mkv",
        "season": 1,
        "episode": 1,
        "title": "   ",
    }

    with pytest.raises(MappingError, match="title must be a non-empty string"):
        from_dict(value)
