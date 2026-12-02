"""Tests for explicit episode-map NFO generation."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from media_curator.features.nfo.api import generate_mapped_episode_nfos
from media_curator.mapping import from_dict


def _episode_map(file_name: str = "Show - 01.mkv") -> object:
    return {
        "series": {"title": "Show"},
        "episodes": [
            {
                "file": file_name,
                "season": 0,
                "episode": 2,
                "title": "A & B <C>",
                "tmdb_episode_id": 456,
            }
        ],
    }


def test_mapped_nfo_has_explicit_numbers_and_escaped_title(tmp_path: Path) -> None:
    video = tmp_path / "Show - 01.mkv"
    video.touch()

    result = generate_mapped_episode_nfos(tmp_path, from_dict(_episode_map()))

    nfo = video.with_suffix(".nfo")
    root = ET.parse(nfo).getroot()
    assert result.created == [nfo]
    assert root.findtext("title") == "A & B <C>"
    assert root.findtext("season") == "0"
    assert root.findtext("episode") == "2"
    assert root.findtext("uniqueid") == "456"


def test_mapped_dry_run_reports_without_writing(tmp_path: Path) -> None:
    video = tmp_path / "Show - 01.mkv"
    video.touch()

    result = generate_mapped_episode_nfos(
        tmp_path,
        from_dict(_episode_map()),
        dry_run=True,
    )

    assert result.created == [video.with_suffix(".nfo")]
    assert not video.with_suffix(".nfo").exists()


def test_existing_nfo_skipped_then_force_updated(tmp_path: Path) -> None:
    video = tmp_path / "Show - 01.mkv"
    video.touch()
    nfo = video.with_suffix(".nfo")
    nfo.write_text("old", encoding="utf-8")
    episode_map = from_dict(_episode_map())

    skipped = generate_mapped_episode_nfos(tmp_path, episode_map)
    assert skipped.skipped == [nfo]
    assert nfo.read_text(encoding="utf-8") == "old"

    updated = generate_mapped_episode_nfos(tmp_path, episode_map, force=True)
    assert updated.updated == [nfo]
    assert ET.parse(nfo).getroot().findtext("episode") == "2"


def test_missing_video_reported(tmp_path: Path) -> None:
    result = generate_mapped_episode_nfos(tmp_path, from_dict(_episode_map()))

    assert result.created == []
    assert len(result.errors) == 1
    assert result.errors[0].startswith("Show - 01.mkv:")
