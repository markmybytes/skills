"""Tests for movie placement and extras archival."""

from __future__ import annotations

from pathlib import Path

import pytest

from media_curator.features.organize.movie import organize_movie


def test_moves_single_video_and_preserves_name(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "release").mkdir(parents=True)
    video = source_root / "release" / "Movie.2026.1080p.mkv"
    video.write_bytes(b"media")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    destination = library_root / "Movie (2026)" / video.name
    assert result.errors == []
    assert result.files_placed == [(video, destination)]
    assert destination.read_bytes() == b"media"
    assert not video.exists()
    assert not destination.with_suffix(".nfo").exists()


@pytest.mark.parametrize(
    "folder_name",
    [
        pytest.param("", id="empty"),
        pytest.param("   ", id="blank"),
        pytest.param(".", id="dot"),
        pytest.param("..", id="traversal"),
        pytest.param("../escape", id="traversal-with-separator"),
        pytest.param("/abs/movie", id="absolute"),
        pytest.param("C:\\abs\\movie", id="windows-absolute"),
        pytest.param("Movie/2026", id="posix-separator"),
        pytest.param("Movie\\2026", id="windows-separator"),
        pytest.param("Movie\x00", id="nul"),
        pytest.param('Movie: "2026"?', id="reserved-chars"),
        pytest.param("Movie.", id="trailing-dot"),
        pytest.param("Movie ", id="trailing-space"),
        pytest.param("CON", id="device-con"),
        pytest.param("nul.txt", id="device-nul-with-extension"),
        pytest.param("com1", id="device-com1"),
        pytest.param("LPT9.mkv", id="device-lpt9-with-extension"),
    ],
)
def test_invalid_folder_name_is_an_error(tmp_path: Path, folder_name: str) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")

    result = organize_movie(source_root, library_root, folder_name)

    assert result.errors == [f"Invalid movie folder name: {folder_name!r}"]
    assert result.files_placed == []
    assert result.extras == []
    assert video.exists()
    assert not library_root.exists()


def test_device_like_name_is_accepted(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")

    result = organize_movie(source_root, library_root, "Constantine (2005)")

    assert result.errors == []
    assert (library_root / "Constantine (2005)" / video.name).exists()


def test_localized_folder_name_is_used(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")

    result = organize_movie(source_root, library_root, "千と千尋の神隠し (2001)")

    destination = library_root / "千と千尋の神隠し (2001)" / video.name
    assert result.errors == []
    assert result.files_placed == [(video, destination)]
    assert destination.read_bytes() == b"media"


def test_multiple_videos_block_moves(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie A.mkv").write_bytes(b"a")
    (source_root / "sample.mp4").write_bytes(b"b")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    assert result.files_placed == []
    assert result.errors == ["Expected exactly one video, 2 videos found"]
    assert not library_root.exists()


def test_no_video_is_an_error(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    source_root.mkdir()
    (source_root / "readme.txt").write_text("x", encoding="utf-8")

    result = organize_movie(source_root, tmp_path / "library", "Movie (2026)")

    assert result.files_placed == []
    assert result.errors == ["Expected exactly one video, no main video found"]


def test_artwork_stays_in_movie_folder(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "Artwork").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    poster = source_root / "Artwork" / "poster.jpg"
    poster.write_bytes(b"poster")
    logo = source_root / "logo.png"
    logo.write_bytes(b"logo")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert (movie_dir / "poster.jpg").read_bytes() == b"poster"
    assert (movie_dir / "logo.png").read_bytes() == b"logo"
    assert not (movie_dir / "EXTRA").exists()
    assert (poster, movie_dir / "poster.jpg") in result.extras


def test_other_files_go_to_extra_tree(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "Featurettes").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    info = source_root / "Featurettes" / "info.txt"
    info.write_text("extras", encoding="utf-8")
    (source_root / "notes.txt").write_text("notes", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    extra_root = library_root / "Movie (2026)" / "EXTRA"
    assert result.errors == []
    assert (extra_root / "Featurettes" / "info.txt").read_text(encoding="utf-8") == "extras"
    assert (extra_root / "notes.txt").exists()
    assert (info, extra_root / "Featurettes" / "info.txt") in result.extras


def test_unpaired_subtitle_in_subs_is_reported(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    subtitle = source_root / "subs" / "Other.srt"
    subtitle.write_text("sub", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)", place_subtitles=True)

    assert result.errors == []
    assert result.subtitles_unpaired == [subtitle]
    assert result.subtitles_placed == []
    assert subtitle.exists()
    assert not (library_root / "Movie (2026)" / "EXTRA").exists()


def test_paired_subtitles_normalized_from_subs_and_video_parent(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    traditional = source_root / "subs" / "Movie.CHT.srt"
    traditional.write_text("trad", encoding="utf-8")
    simplified = source_root / "subs" / "Movie_chs.forced.srt"
    simplified.write_text("simp", encoding="utf-8")
    english = source_root / "Movie.eng.srt"
    english.write_text("eng", encoding="utf-8")
    commentary = source_root / "Movie - Commentary.srt"
    commentary.write_text("commentary", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)", place_subtitles=True)

    movie_dir = library_root / "Movie (2026)"
    placed = dict(result.subtitles_placed)
    assert result.subtitle_errors == []
    assert placed[traditional] == movie_dir / "Movie.zh-Hant.srt"
    assert placed[simplified] == movie_dir / "Movie.zh-CN.forced.srt"
    assert placed[english] == movie_dir / "Movie.en.srt"
    assert placed[commentary] == movie_dir / "Movie.Commentary.srt"
    assert (movie_dir / "Movie.zh-Hant.srt").read_text(encoding="utf-8") == "trad"
    assert (movie_dir / "Movie.zh-CN.forced.srt").read_text(encoding="utf-8") == "simp"
    assert not traditional.exists()
    assert not simplified.exists()
    assert not english.exists()
    assert not commentary.exists()
    assert not (movie_dir / "EXTRA").exists()


def test_subtitle_conflict_is_reported_without_overwrite(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie.mkv").write_bytes(b"media")
    subtitle = source_root / "Movie.eng.srt"
    subtitle.write_text("new", encoding="utf-8")
    existing = library_root / "Movie (2026)" / "Movie.en.srt"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"old")

    result = organize_movie(source_root, library_root, "Movie (2026)", place_subtitles=True)

    assert result.subtitle_errors == [f"Subtitle destination conflict: {existing}"]
    assert result.subtitles_placed == []
    assert existing.read_bytes() == b"old"
    assert subtitle.exists()


def test_place_subtitles_false_leaves_subtitles_for_standalone_task(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "release").mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")
    subscribed = source_root / "subs" / "Movie.CHT.srt"
    subscribed.write_text("trad", encoding="utf-8")
    sidecar = source_root / "Movie.eng.srt"
    sidecar.write_text("eng", encoding="utf-8")
    nested = source_root / "release" / "Movie.chs.srt"
    nested.write_text("simp", encoding="utf-8")
    unpaired = source_root / "subs" / "Other.srt"
    unpaired.write_text("other", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)", place_subtitles=False)

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.files_placed == [(video, movie_dir / "Movie.mkv")]
    assert result.subtitles_placed == []
    assert result.subtitles_unpaired == []
    assert result.subtitle_errors == []
    assert result.extras == []
    assert not (movie_dir / "EXTRA").exists()
    for subtitle in (subscribed, sidecar, nested, unpaired):
        assert subtitle.exists()


def test_dry_run_reports_subtitles_without_writing(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    subtitle = source_root / "subs" / "Movie.CHT.srt"
    subtitle.write_text("trad", encoding="utf-8")

    result = organize_movie(
        source_root, library_root, "Movie (2026)", dry_run=True, place_subtitles=True
    )

    assert result.subtitle_errors == []
    assert result.subtitles_placed == [
        (subtitle, library_root / "Movie (2026)" / "Movie.zh-Hant.srt")
    ]
    assert not library_root.exists()
    assert subtitle.exists()


def test_default_skips_subtitle_placement(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")
    subtitle = source_root / "Movie.eng.srt"
    subtitle.write_text("eng", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.files_placed == [(video, movie_dir / "Movie.mkv")]
    assert result.subtitles_placed == []
    assert result.subtitles_unpaired == []
    assert result.subtitle_errors == []
    assert subtitle.exists()
    assert not (movie_dir / "Movie.en.srt").exists()


def test_never_overwrites_existing_destination(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie.mkv").write_bytes(b"new")
    existing = library_root / "Movie (2026)" / "Movie.mkv"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"old")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    assert result.files_placed == []
    assert result.errors == [f"Destination conflict: {existing}"]
    assert existing.read_bytes() == b"old"
    assert (source_root / "Movie.mkv").exists()


def test_dry_run_makes_no_changes(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")
    poster = source_root / "poster.jpg"
    poster.write_bytes(b"poster")

    result = organize_movie(source_root, library_root, "Movie (2026)", dry_run=True)

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.files_placed == [(video, movie_dir / "Movie.mkv")]
    assert result.extras == [(poster, movie_dir / "poster.jpg")]
    assert not library_root.exists()
    assert video.exists() and poster.exists()
