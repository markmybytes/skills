"""Tests for staging staged subtitles beside an organized movie video."""

from __future__ import annotations

from pathlib import Path

from media_curator.features.subtitles.movie import place_movie_subtitles


def _library(tmp_path: Path, *video_names: str) -> tuple[Path, Path]:
    library_root = tmp_path / "library"
    movie_dir = library_root / "Movie (2026)"
    movie_dir.mkdir(parents=True)
    for name in video_names:
        (movie_dir / name).write_bytes(b"media")
    return library_root, movie_dir


def test_invalid_folder_name_is_an_error(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    subtitle = staging / "Movie.eng.srt"
    subtitle.write_text("sub", encoding="utf-8")

    result = place_movie_subtitles(staging, tmp_path / "library", "../escape")

    assert result.errors == ["Invalid movie folder name: '../escape'"]
    assert result.placed == []
    assert subtitle.exists()


def test_missing_movie_folder_is_an_error(tmp_path: Path) -> None:
    result = place_movie_subtitles(tmp_path / "staging", tmp_path / "library", "Movie (2026)")

    assert result.errors == [f"Missing movie folder: {tmp_path / 'library' / 'Movie (2026)'}"]
    assert result.placed == []


def test_multiple_videos_are_an_error(tmp_path: Path) -> None:
    library_root, _movie_dir = _library(tmp_path, "Movie.mkv", "Sample.mp4")

    result = place_movie_subtitles(tmp_path / "staging", library_root, "Movie (2026)")

    assert result.errors == ["Expected exactly one video, 2 videos found"]
    assert result.placed == []


def test_missing_video_is_an_error(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path)
    (movie_dir / "notes.txt").write_text("x", encoding="utf-8")

    result = place_movie_subtitles(tmp_path / "staging", library_root, "Movie (2026)")

    assert result.errors == ["Expected exactly one video, no main video found"]
    assert result.placed == []


def test_pairs_recursively_from_subs_and_nested_dirs(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path, "Movie.2026.mkv")
    staging = tmp_path / "staging"
    (staging / "subs").mkdir(parents=True)
    (staging / "release").mkdir()
    traditional = staging / "subs" / "Movie.2026.CHT.srt"
    traditional.write_text("trad", encoding="utf-8")
    english = staging / "release" / "Movie.2026.eng.srt"
    english.write_text("eng", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    assert result.errors == []
    assert result.unpaired == []
    assert result.placed == [
        (traditional, movie_dir / "Movie.2026.zh-hant.srt"),
        (english, movie_dir / "Movie.2026.en.srt"),
    ]
    assert (movie_dir / "Movie.2026.zh-hant.srt").read_text(encoding="utf-8") == "trad"
    assert not traditional.exists()
    assert not english.exists()


def test_unpaired_subtitle_stays_and_is_reported(tmp_path: Path) -> None:
    library_root, _movie_dir = _library(tmp_path, "Movie.2026.mkv")
    staging = tmp_path / "staging"
    (staging / "subs").mkdir(parents=True)
    unpaired = staging / "subs" / "Other.srt"
    unpaired.write_text("sub", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    assert result.errors == []
    assert result.placed == []
    assert result.unpaired == [unpaired]
    assert unpaired.exists()


def test_conflict_never_overwrites(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path, "Movie.mkv")
    existing = movie_dir / "Movie.en.srt"
    existing.write_text("old", encoding="utf-8")
    staging = tmp_path / "staging"
    staging.mkdir()
    subtitle = staging / "Movie.eng.srt"
    subtitle.write_text("new", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    assert result.placed == []
    assert result.errors == [f"Subtitle destination conflict: {existing}"]
    assert existing.read_text(encoding="utf-8") == "old"
    assert subtitle.read_text(encoding="utf-8") == "new"


def test_subs_copy_wins_over_sidecar_duplicate(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path, "Movie.mkv")
    staging = tmp_path / "staging"
    (staging / "subs").mkdir(parents=True)
    preferred = staging / "subs" / "Movie.chs.srt"
    preferred.write_text("subs", encoding="utf-8")
    duplicate = staging / "Movie.chs.srt"
    duplicate.write_text("sidecar", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    destination = movie_dir / "Movie.zh-hans.srt"
    assert result.errors == []
    assert result.placed == [(preferred, destination)]
    assert result.skipped == [duplicate]
    assert result.unpaired == []
    assert destination.read_text(encoding="utf-8") == "subs"
    assert duplicate.exists()


def test_existing_destination_is_skipped(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path, "Movie.mkv")
    destination = movie_dir / "Movie.en.srt"
    staging = tmp_path / "staging"
    staging.mkdir()
    subtitle = staging / "Movie.eng.srt"
    subtitle.write_text("new", encoding="utf-8")
    destination.hardlink_to(subtitle)

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    assert result.errors == []
    assert result.placed == []
    assert result.skipped == [destination]


def test_dry_run_reports_without_writing(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path, "Movie.mkv")
    staging = tmp_path / "staging"
    staging.mkdir()
    subtitle = staging / "Movie.eng.srt"
    subtitle.write_text("sub", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)", dry_run=True)

    assert result.errors == []
    assert result.placed == [(subtitle, movie_dir / "Movie.en.srt")]
    assert subtitle.exists()
    assert not (movie_dir / "Movie.en.srt").exists()


def test_vobsub_pair_moves_together(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path, "Movie.mkv")
    staging = tmp_path / "staging"
    staging.mkdir()
    idx = staging / "Movie.chs.idx"
    sub = staging / "Movie.chs.sub"
    idx.write_text("idx", encoding="utf-8")
    sub.write_text("sub", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    assert result.errors == []
    assert result.unpaired == []
    assert result.placed == [
        (idx, movie_dir / "Movie.zh-hans.idx"),
        (sub, movie_dir / "Movie.zh-hans.sub"),
    ]
    assert (movie_dir / "Movie.zh-hans.idx").read_text(encoding="utf-8") == "idx"
    assert (movie_dir / "Movie.zh-hans.sub").read_text(encoding="utf-8") == "sub"


def test_lone_vobsub_reported_unpaired(tmp_path: Path) -> None:
    library_root, _movie_dir = _library(tmp_path, "Movie.mkv")
    staging = tmp_path / "staging"
    staging.mkdir()
    lone = staging / "Movie.chs.sub"
    lone.write_text("sub", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    assert result.placed == []
    assert result.errors == []
    assert result.unpaired == [lone]
    assert lone.exists()


def test_collision_reported_and_loser_skipped(tmp_path: Path) -> None:
    library_root, movie_dir = _library(tmp_path, "Movie.mkv")
    staging = tmp_path / "staging"
    (staging / "subs").mkdir(parents=True)
    winner = staging / "subs" / "Movie.chs.srt"
    loser = staging / "Movie.sc.srt"
    winner.write_text("win", encoding="utf-8")
    loser.write_text("lose", encoding="utf-8")

    result = place_movie_subtitles(staging, library_root, "Movie (2026)")

    destination = movie_dir / "Movie.zh-hans.srt"
    assert result.errors == []
    assert result.placed == [(winner, destination)]
    assert result.skipped == [loser]
    assert result.subtitle_collisions == [
        {
            "video": movie_dir / "Movie.mkv",
            "sources": [winner, loser],
            "normalized": "Movie.zh-hans.srt",
        }
    ]
    assert loser.exists()
