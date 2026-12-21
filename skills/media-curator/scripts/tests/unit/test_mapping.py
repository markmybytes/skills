"""Episode mapping validation tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from media_curator.mapping import EpisodeMapping, MappingError, from_dict, load, to_dict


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


def test_original_language_round_trip() -> None:
    value = _valid_map()
    value["series"]["original_language"] = "ja"  # type: ignore[index]

    episode_map = from_dict(value)

    assert episode_map.series.original_language == "ja"
    assert to_dict(episode_map)["series"] == {
        "title": "Show",
        "year": 2026,
        "tmdb_id": 123,
        "original_language": "ja",
    }


def test_original_language_absent_is_valid() -> None:
    episode_map = from_dict(_valid_map())

    assert episode_map.series.original_language is None
    assert "original_language" not in to_dict(episode_map)["series"]  # type: ignore[operator]


@pytest.mark.parametrize("value", ["JA", "jpn", "j", "", 12])
def test_invalid_original_language_rejected(value: object) -> None:
    mapping = _valid_map()
    mapping["series"]["original_language"] = value  # type: ignore[index]

    with pytest.raises(MappingError, match="series.original_language"):
        from_dict(mapping)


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


def test_episode_end_defaults_to_none() -> None:
    mapping = EpisodeMapping(file="Show - 01.mkv", season=1, episode=1, title="One")

    assert mapping.episode_end is None


def test_episode_end_round_trip() -> None:
    value = _valid_map()
    value["episodes"][0]["episode_end"] = 3  # type: ignore[index]

    episode_map = from_dict(value)

    assert episode_map.episodes[0].episode_end == 3
    assert episode_map.episodes[1].episode_end is None
    assert to_dict(episode_map) == value


def test_episode_end_before_episode_rejected() -> None:
    value = _valid_map()
    value["episodes"][0]["episode_end"] = 0  # type: ignore[index]

    with pytest.raises(MappingError, match="episode_end must be >= episode"):
        from_dict(value)


def test_negative_episode_end_rejected() -> None:
    value = _valid_map()
    value["episodes"][0]["episode_end"] = -1  # type: ignore[index]

    with pytest.raises(MappingError, match="non-negative integer"):
        from_dict(value)


def test_overlapping_episode_ranges_rejected() -> None:
    value = _valid_map()
    value["episodes"] = [  # type: ignore[index]
        {
            "file": "Show - 01-03.mkv",
            "season": 1,
            "episode": 1,
            "episode_end": 3,
            "title": "Batch one",
        },
        {
            "file": "Show - 03-04.mkv",
            "season": 1,
            "episode": 3,
            "episode_end": 4,
            "title": "Batch two",
        },
    ]

    with pytest.raises(MappingError, match="episode ranges must not overlap"):
        from_dict(value)


def test_single_inside_range_rejected() -> None:
    value = _valid_map()
    value["episodes"] = [  # type: ignore[index]
        {
            "file": "Show - 01-02.mkv",
            "season": 1,
            "episode": 1,
            "episode_end": 2,
            "title": "Batch",
        },
        {
            "file": "Show - 02.mkv",
            "season": 1,
            "episode": 2,
            "title": "Single",
        },
    ]

    with pytest.raises(MappingError, match="episode ranges must not overlap"):
        from_dict(value)


def test_adjacent_ranges_and_other_seasons_allowed() -> None:
    value = {
        "series": {"title": "Show"},
        "episodes": [
            {
                "file": "Show - 01-02.mkv",
                "season": 1,
                "episode": 1,
                "episode_end": 2,
                "title": "Batch one",
            },
            {
                "file": "Show - 03-04.mkv",
                "season": 1,
                "episode": 3,
                "episode_end": 4,
                "title": "Batch two",
            },
            {
                "file": "Show - S00E01.mkv",
                "season": 0,
                "episode": 1,
                "episode_end": 2,
                "title": "Special",
            },
        ],
    }

    episode_map = from_dict(value)

    assert len(episode_map.episodes) == 3
