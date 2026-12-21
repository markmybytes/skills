"""Tests for mapped subtitle sidecar placement."""

from __future__ import annotations

from pathlib import Path

import pytest

from media_curator.features.subtitles.mapped import (
    place_episode_subtitles,
    place_staged_subtitles,
)
from media_curator.mapping import from_dict


def _episode_map(file: str = "Show - 01.mkv", season: int = 2) -> object:
    return {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [
            {
                "file": file,
                "season": season,
                "episode": 3,
                "title": "Episode",
            }
        ],
    }


def test_places_paired_subtitle_and_moves_source(tmp_path: Path) -> None:
    source_video = tmp_path / "downloads" / "Show - 01.mkv"
    source_video.parent.mkdir()
    source_video.touch()
    subtitle = source_video.with_name("Show - 01.cht.srt")
    subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n", encoding="utf-8")
    destination_video = tmp_path / "library" / "Show - 01.mkv"

    result = place_episode_subtitles(source_video, destination_video, transfer_mode="move")

    destination = destination_video.with_name("Show - 01.zh-hant.srt")
    assert result.errors == []
    assert result.placed == [(subtitle, destination)]
    assert not subtitle.exists()
    assert destination.is_file()


def test_places_underscore_and_dash_subtitles_without_source_video(tmp_path: Path) -> None:
    source_root = tmp_path / "staging"
    source_root.mkdir()
    source_video = source_root / "Show - 01.mkv"
    underscore = source_root / "Show - 01_chs.ass"
    underscore.write_text("simp", encoding="utf-8")
    dash = source_root / "Show - 01 - signs.ass"
    dash.write_text("signs", encoding="utf-8")
    destination_video = tmp_path / "library" / source_video.name

    result = place_episode_subtitles(source_video, destination_video, transfer_mode="move")

    assert result.errors == []
    assert result.placed == [
        (dash, destination_video.with_name("Show - 01.signs.ass")),
        (underscore, destination_video.with_name("Show - 01.zh-hans.ass")),
    ]
    assert not underscore.exists()
    assert not dash.exists()


def test_missing_staging_parent_is_not_an_error(tmp_path: Path) -> None:
    source_video = tmp_path / "gone" / "Show - 01.mkv"
    destination_video = tmp_path / "library" / source_video.name

    result = place_episode_subtitles(source_video, destination_video)

    assert result.placed == []
    assert result.errors == []


def test_unpaired_subtitle_ignored(tmp_path: Path) -> None:
    source_video = tmp_path / "Show - 01.mkv"
    source_video.touch()
    subtitle = tmp_path / "Other - 01.cht.srt"
    subtitle.touch()

    result = place_episode_subtitles(source_video, tmp_path / "library" / source_video.name)

    assert result.placed == []
    assert result.errors == []


def test_staged_pairs_and_moves_subtitles(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    candidate = tmp_path / "candidate"
    subtitles = [
        subs / "Show - 01.cht.srt",
        subs / "Show - 01_chs.ass",
        subs / "Show - 01 - signs.ass",
    ]
    for subtitle in subtitles:
        subtitle.write_text("subtitle", encoding="utf-8")

    result = place_staged_subtitles(staging, candidate, from_dict(_episode_map()))

    season = candidate / "Show (2026) [tmdbid-123]" / "Season 02"
    expected = {
        "Show - 01.cht.srt": "Show - 01.zh-hant.srt",
        "Show - 01_chs.ass": "Show - 01.zh-hans.ass",
        "Show - 01 - signs.ass": "Show - 01.signs.ass",
    }
    assert result.errors == []
    assert result.unpaired == []
    assert result.placed == [
        (subtitle, season / expected[subtitle.name]) for subtitle in sorted(subtitles)
    ]
    assert all(not subtitle.exists() for subtitle in subtitles)
    assert all(
        (season / expected[subtitle.name]).read_text(encoding="utf-8") == "subtitle"
        for subtitle in subtitles
    )


def test_staged_nested_episode_path(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    (staging / "subs").mkdir(parents=True)
    (staging / "Show").mkdir()
    (staging / "Show" / "Show - 01.mkv").write_bytes(b"media")
    subtitle = staging / "subs" / "Show - 01.cht.srt"
    subtitle.write_text("subtitle", encoding="utf-8")

    result = place_staged_subtitles(
        staging, tmp_path / "candidate", from_dict(_episode_map("Show/Show - 01.mkv"))
    )

    destination = (
        tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.zh-hant.srt"
    )
    assert result.errors == []
    assert result.placed == [(subtitle, destination)]
    assert destination.read_text(encoding="utf-8") == "subtitle"


def test_staged_unpaired_subtitle_reported(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    (staging / "Show - 01.mkv").write_bytes(b"media")
    paired = subs / "Show - 01.cht.srt"
    paired.write_text("subtitle", encoding="utf-8")
    unpaired = subs / "Other.cht.srt"
    unpaired.write_text("subtitle", encoding="utf-8")

    result = place_staged_subtitles(staging, tmp_path / "candidate", from_dict(_episode_map()))

    assert result.errors == []
    assert result.unpaired == [unpaired]
    assert not paired.exists()
    assert unpaired.exists()


def test_staged_conflict_errors_without_overwrite(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    subtitle = subs / "Show - 01.cht.srt"
    subtitle.write_text("new", encoding="utf-8")
    destination = (
        tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.zh-hant.srt"
    )
    destination.parent.mkdir(parents=True)
    destination.write_text("old", encoding="utf-8")

    result = place_staged_subtitles(staging, tmp_path / "candidate", from_dict(_episode_map()))

    assert result.placed == []
    assert result.errors == [f"Subtitle destination conflict: {destination}"]
    assert subtitle.read_text(encoding="utf-8") == "new"
    assert destination.read_text(encoding="utf-8") == "old"


def test_staged_dry_run_writes_nothing(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    subtitle = subs / "Show - 01.cht.srt"
    subtitle.write_text("subtitle", encoding="utf-8")
    candidate = tmp_path / "candidate"

    result = place_staged_subtitles(staging, candidate, from_dict(_episode_map()), dry_run=True)

    expected = candidate / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.zh-hant.srt"
    assert result.errors == []
    assert result.placed == [(subtitle, expected)]
    assert not candidate.exists()
    assert subtitle.exists()


def test_staged_existing_destination_sidecar_skipped(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    subtitle = subs / "Show - 01.cht.srt"
    subtitle.write_text("subtitle", encoding="utf-8")
    destination = (
        tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.zh-hant.srt"
    )
    destination.parent.mkdir(parents=True)
    destination.hardlink_to(subtitle)

    result = place_staged_subtitles(staging, tmp_path / "candidate", from_dict(_episode_map()))

    assert result.errors == []
    assert result.placed == []
    assert result.skipped == [destination]
    assert subtitle.exists()


@pytest.mark.parametrize(
    ("subtitle_name", "expected_name"),
    [
        ("Show - 01.cht.srt", "Show - 01.zh-hant.srt"),
        ("Show - 01.CHT.srt", "Show - 01.zh-hant.srt"),
        ("Show - 01.chs.srt", "Show - 01.zh-hans.srt"),
        ("Show - 01.eng.srt", "Show - 01.en.srt"),
        ("Show - 01.foo.srt", "Show - 01.foo.srt"),
    ],
)
def test_staged_normalizes_locale_tokens(
    tmp_path: Path, subtitle_name: str, expected_name: str
) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    subtitle = subs / subtitle_name
    subtitle.write_text("subtitle", encoding="utf-8")

    result = place_staged_subtitles(staging, tmp_path / "candidate", from_dict(_episode_map()))

    destination = tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02" / expected_name
    assert result.errors == []
    assert result.placed == [(subtitle, destination)]
    assert destination.read_text(encoding="utf-8") == "subtitle"


def test_staged_scans_subtitles_beside_source_video(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    episode_dir = staging / "Show"
    episode_dir.mkdir(parents=True)
    (episode_dir / "Show - 01.mkv").write_bytes(b"media")
    subtitle = episode_dir / "Show - 01.cht.srt"
    subtitle.write_text("subtitle", encoding="utf-8")

    result = place_staged_subtitles(
        staging, tmp_path / "candidate", from_dict(_episode_map("Show/Show - 01.mkv"))
    )

    destination = (
        tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.zh-hant.srt"
    )
    assert result.errors == []
    assert result.placed == [(subtitle, destination)]
    assert not subtitle.exists()
    assert destination.read_text(encoding="utf-8") == "subtitle"


def test_staged_prefers_subs_copy_over_sidecar_duplicate(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    (staging / "Show - 01.mkv").write_bytes(b"media")
    preferred = subs / "Show - 01.chs.srt"
    preferred.write_text("subs", encoding="utf-8")
    duplicate = staging / "Show - 01.chs.srt"
    duplicate.write_text("sidecar", encoding="utf-8")

    result = place_staged_subtitles(staging, tmp_path / "candidate", from_dict(_episode_map()))

    destination = (
        tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.zh-hans.srt"
    )
    assert result.errors == []
    assert result.placed == [(preferred, destination)]
    assert result.skipped == [duplicate]
    assert result.unpaired == []
    assert destination.read_text(encoding="utf-8") == "subs"
    assert duplicate.exists()


def test_staged_preserves_flags(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    subtitles = [
        subs / "Show - 01.chs.forced.srt",
        subs / "Show - 01.eng.sdh.srt",
    ]
    for subtitle in subtitles:
        subtitle.write_text("subtitle", encoding="utf-8")

    result = place_staged_subtitles(staging, tmp_path / "candidate", from_dict(_episode_map()))

    season = tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02"
    expected = {
        "Show - 01.chs.forced.srt": "Show - 01.zh-hans.forced.srt",
        "Show - 01.eng.sdh.srt": "Show - 01.en.sdh.srt",
    }
    assert result.errors == []
    assert result.placed == [
        (subtitle, season / expected[subtitle.name]) for subtitle in sorted(subtitles)
    ]


def test_vobsub_pair_moves_together_from_episode_sidecar(tmp_path: Path) -> None:
    source_video = tmp_path / "staging" / "Show - 01.mkv"
    source_video.parent.mkdir()
    source_video.touch()
    idx = source_video.with_name("Show - 01.chs.idx")
    sub = source_video.with_name("Show - 01.chs.sub")
    idx.write_text("idx", encoding="utf-8")
    sub.write_text("sub", encoding="utf-8")
    destination_video = tmp_path / "library" / source_video.name

    result = place_episode_subtitles(source_video, destination_video)

    assert result.errors == []
    assert result.placed == [
        (idx, destination_video.with_name("Show - 01.zh-hans.idx")),
        (sub, destination_video.with_name("Show - 01.zh-hans.sub")),
    ]
    assert not idx.exists()
    assert not sub.exists()
    assert destination_video.with_name("Show - 01.zh-hans.idx").read_text(encoding="utf-8") == "idx"
    assert destination_video.with_name("Show - 01.zh-hans.sub").read_text(encoding="utf-8") == "sub"


def test_lone_vobsub_reported_unpaired(tmp_path: Path) -> None:
    source_video = tmp_path / "Show - 01.mkv"
    source_video.touch()
    lone_idx = tmp_path / "Show - 01.chs.idx"
    lone_idx.write_text("idx", encoding="utf-8")

    result = place_episode_subtitles(source_video, tmp_path / "library" / source_video.name)

    assert result.placed == []
    assert result.errors == []
    assert result.unpaired == [lone_idx]
    assert lone_idx.exists()


def test_collision_reported_and_loser_skipped(tmp_path: Path) -> None:
    source_video = tmp_path / "Show - 01.mkv"
    source_video.touch()
    winner = tmp_path / "Show - 01.chs.srt"
    loser = tmp_path / "Show - 01.sc.srt"
    winner.write_text("win", encoding="utf-8")
    loser.write_text("lose", encoding="utf-8")
    destination_video = tmp_path / "library" / source_video.name

    result = place_episode_subtitles(source_video, destination_video)

    destination = destination_video.with_name("Show - 01.zh-hans.srt")
    assert result.errors == []
    assert result.placed == [(winner, destination)]
    assert result.skipped == [loser]
    assert result.subtitle_collisions == [
        {
            "video": destination_video,
            "sources": [winner, loser],
            "normalized": "Show - 01.zh-hans.srt",
        }
    ]
    assert loser.exists()


def test_staged_vobsub_pair_and_collision(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    idx = subs / "Show - 01.chs.idx"
    sub = subs / "Show - 01.chs.sub"
    idx.write_text("idx", encoding="utf-8")
    sub.write_text("sub", encoding="utf-8")
    loser = subs / "Show - 01.sc.idx"
    loser_sub = subs / "Show - 01.sc.sub"
    loser.write_text("lose", encoding="utf-8")
    loser_sub.write_text("lose", encoding="utf-8")

    result = place_staged_subtitles(staging, tmp_path / "candidate", from_dict(_episode_map()))

    season = tmp_path / "candidate" / "Show (2026) [tmdbid-123]" / "Season 02"
    assert result.errors == []
    assert result.placed == [
        (idx, season / "Show - 01.zh-hans.idx"),
        (sub, season / "Show - 01.zh-hans.sub"),
    ]
    assert result.skipped == [loser, loser_sub]
    assert result.subtitle_collisions == [
        {
            "video": season / "Show - 01.mkv",
            "sources": [idx, sub, loser, loser_sub],
            "normalized": "Show - 01.zh-hans.idx",
        }
    ]
    assert loser.exists()
    assert loser_sub.exists()
