"""Tests for mapped subtitle sidecar placement."""

from __future__ import annotations

from pathlib import Path

from media_curator.features.subtitles.mapped import place_episode_subtitles


def test_places_paired_subtitle_and_preserves_source(tmp_path: Path) -> None:
    source_video = tmp_path / "downloads" / "Show - 01.mkv"
    source_video.parent.mkdir()
    source_video.touch()
    subtitle = source_video.with_name("Show - 01.cht.srt")
    subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
    destination_video = tmp_path / "library" / "Show - 01.mkv"

    result = place_episode_subtitles(source_video, destination_video, transfer_mode="hardlink")

    destination = destination_video.with_name("Show - 01.cht.srt")
    assert result.errors == []
    assert result.placed == [(subtitle, destination)]
    assert subtitle.exists()
    assert subtitle.samefile(destination)


def test_unpaired_subtitle_ignored(tmp_path: Path) -> None:
    source_video = tmp_path / "Show - 01.mkv"
    source_video.touch()
    subtitle = tmp_path / "Other - 01.cht.srt"
    subtitle.touch()

    result = place_episode_subtitles(source_video, tmp_path / "library" / source_video.name)

    assert result.placed == []
    assert result.errors == []
