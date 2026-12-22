"""Tests for movie placement and extras archival."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import media_curator.features.organize.movie as movie_module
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


def test_token_video_resolves_multi_video_ambiguity(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    main = source_root / "Movie A.mkv"
    main.write_bytes(b"a" * 100)
    sample = source_root / "sample.mp4"
    sample.write_bytes(b"b" * 100)

    result = organize_movie(source_root, library_root, "Movie (2026)", main_video="Movie A.mkv")

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.files_placed == [(main, movie_dir / "Movie A.mkv")]
    assert result.extra_videos == ["sample.mp4"]
    assert result.extras == [(sample, movie_dir / "EXTRA" / "sample.mp4")]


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


def test_unpaired_sidecar_is_reported_and_subs_tree_untouched(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    unpaired = source_root / "Other.srt"
    unpaired.write_text("other", encoding="utf-8")
    subs_subtitle = source_root / "subs" / "Movie.eng.srt"
    subs_subtitle.write_text("subs", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    assert result.errors == []
    assert result.subtitles_unpaired == [unpaired]
    assert result.subtitles_placed == []
    assert unpaired.exists()
    assert subs_subtitle.exists()
    assert result.skipped == [subs_subtitle]
    assert not (library_root / "Movie (2026)" / "EXTRA").exists()


def test_paired_subtitles_normalized_from_video_parent_only(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    traditional = source_root / "Movie.CHT.srt"
    traditional.write_text("trad", encoding="utf-8")
    regional = source_root / "Movie.zh-tw.srt"
    regional.write_text("tw", encoding="utf-8")
    simplified = source_root / "Movie_chs.forced.srt"
    simplified.write_text("simp", encoding="utf-8")
    english = source_root / "Movie.eng.srt"
    english.write_text("eng", encoding="utf-8")
    commentary = source_root / "Movie - Commentary.srt"
    commentary.write_text("commentary", encoding="utf-8")
    subs_copy = source_root / "subs" / "Movie.CHT.srt"
    subs_copy.write_text("subs", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    movie_dir = library_root / "Movie (2026)"
    placed = dict(result.subtitles_placed)
    assert result.errors == []
    assert result.subtitle_errors == []
    assert placed[traditional] == movie_dir / "Movie.zh-hant.srt"
    assert placed[simplified] == movie_dir / "Movie.zh-hans.forced.srt"
    assert placed[english] == movie_dir / "Movie.en.srt"
    assert placed[commentary] == movie_dir / "Movie.Commentary.srt"
    assert placed[regional] == movie_dir / "Movie.zh-tw.srt"
    assert (movie_dir / "Movie.zh-hant.srt").read_text(encoding="utf-8") == "trad"
    assert (movie_dir / "Movie.zh-hans.forced.srt").read_text(encoding="utf-8") == "simp"
    assert (movie_dir / "Movie.zh-tw.srt").read_text(encoding="utf-8") == "tw"
    assert not traditional.exists()
    assert not regional.exists()
    assert not simplified.exists()
    assert not english.exists()
    assert not commentary.exists()
    assert subs_copy.exists()
    assert result.skipped == [subs_copy]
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
    source_root.mkdir()
    (source_root / "Movie.mkv").write_bytes(b"media")
    subtitle = source_root / "Movie.CHT.srt"
    subtitle.write_text("trad", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)", dry_run=True)

    assert result.subtitle_errors == []
    assert result.subtitles_placed == [
        (subtitle, library_root / "Movie (2026)" / "Movie.zh-hant.srt")
    ]
    assert not library_root.exists()
    assert subtitle.exists()


def test_default_places_sidecar_subtitle(tmp_path: Path) -> None:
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
    assert result.subtitles_placed == [(subtitle, movie_dir / "Movie.en.srt")]
    assert result.subtitles_unpaired == []
    assert result.subtitle_errors == []
    assert not subtitle.exists()
    assert (movie_dir / "Movie.en.srt").is_file()


def test_subs_tree_is_excluded_by_default(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "Movie.mkv").write_bytes(b"media")
    subscribed = source_root / "subs" / "Movie.CHT.srt"
    subscribed.write_text("trad", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.subtitles_placed == []
    assert subscribed.exists()
    assert result.skipped == [subscribed]
    assert not (movie_dir / "EXTRA").exists()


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


def test_casefold_destination_conflict_blocks(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"new")
    existing = library_root / "Movie (2026)" / "movie.mkv"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"old")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    assert result.files_placed == []
    assert len(result.errors) == 1
    assert result.errors[0].casefold() == f"Destination conflict: {existing}".casefold()
    assert existing.read_bytes() == b"old"
    assert video.exists()


def test_part_file_blocks_organize_before_any_move(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "nested").mkdir(parents=True)
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")
    part = source_root / "nested" / "Other.mkv.part"
    part.write_bytes(b"partial")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    assert result.files_placed == []
    assert result.errors == [
        (
            "Partial staging file blocks organize: nested/Other.mkv.part. "
            "Treated as an interrupted staging transfer; inspect it, then delete it "
            "or rename it explicitly if it is a legitimately named file."
        )
    ]
    assert not library_root.exists()
    assert video.exists() and part.exists()


def test_part_preflight_runs_before_video_gate(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    part = source_root / "Movie.mkv.part"
    part.write_bytes(b"partial")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    assert result.files_placed == []
    assert result.errors == [
        (
            "Partial staging file blocks organize: Movie.mkv.part. Treated as an interrupted "
            "staging transfer; inspect it, then delete it or rename it explicitly if it is "
            "a legitimately named file."
        )
    ]
    assert not library_root.exists()


@pytest.mark.parametrize(
    ("track", "expected"),
    [
        pytest.param(
            SimpleNamespace(state="verified", reason="embedded streams: 2", embedded_count=2),
            "verified",
            id="verified-with-embedded",
        ),
        pytest.param(
            SimpleNamespace(state="verified", reason="embedded streams: 0", embedded_count=0),
            "absent",
            id="verified-without-embedded",
        ),
        pytest.param(
            SimpleNamespace(state="inferred", reason="filename tag: SRTx2"),
            "inferred",
            id="inferred",
        ),
        pytest.param(
            SimpleNamespace(state="uninferable", reason="no tag evidence"),
            "uninferable",
            id="uninferable",
        ),
    ],
)
def test_subtitle_state_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, track: object, expected: str
) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie.mkv").write_bytes(b"media")
    monkeypatch.setattr(movie_module, "subtitle_track_state", lambda _path: track)

    result = organize_movie(source_root, library_root, "Movie (2026)")

    destination = library_root / "Movie (2026)" / "Movie.mkv"
    assert result.errors == []
    assert result.subtitle_states == [(destination, expected)]


def test_subtitle_state_reads_interim_reason_without_embedded_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie.mkv").write_bytes(b"media")
    monkeypatch.setattr(
        movie_module,
        "subtitle_track_state",
        lambda _path: SimpleNamespace(state="verified", reason="embedded streams: 0"),
    )

    result = organize_movie(source_root, library_root, "Movie (2026)")

    destination = library_root / "Movie (2026)" / "Movie.mkv"
    assert result.errors == []
    assert result.subtitle_states == [(destination, "absent")]


def test_sidecar_subtitles_force_verified_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie.mkv").write_bytes(b"media")
    (source_root / "Movie.eng.srt").write_text("eng", encoding="utf-8")

    def _fail(_path: Path) -> object:
        raise AssertionError("track state must not be probed when a sidecar exists")

    monkeypatch.setattr(movie_module, "subtitle_track_state", _fail)
    result = organize_movie(source_root, library_root, "Movie (2026)")

    destination = library_root / "Movie (2026)" / "Movie.mkv"
    assert result.errors == []
    assert result.subtitle_states == [(destination, "verified")]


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


def test_small_extra_video_moves_to_extra(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    main = source_root / "Movie.mkv"
    main.write_bytes(b"m" * 1000)
    trailer = source_root / "trailer.mp4"
    trailer.write_bytes(b"t" * 399)

    result = organize_movie(source_root, library_root, "Movie (2026)", main_video="Movie.mkv")

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.files_placed == [(main, movie_dir / "Movie.mkv")]
    assert result.extra_videos == ["trailer.mp4"]
    assert result.extras == [(trailer, movie_dir / "EXTRA" / "trailer.mp4")]
    assert (movie_dir / "EXTRA" / "trailer.mp4").read_bytes() == b"t" * 399
    assert not trailer.exists()


def test_token_extra_video_moves_to_extra_even_when_large(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    main = source_root / "Movie.mkv"
    main.write_bytes(b"m" * 1000)
    trailer = source_root / "trailer.mp4"
    trailer.write_bytes(b"t" * 800)

    result = organize_movie(source_root, library_root, "Movie (2026)", main_video="Movie.mkv")

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.files_placed == [(main, movie_dir / "Movie.mkv")]
    assert result.extra_videos == ["trailer.mp4"]
    assert (movie_dir / "EXTRA" / "trailer.mp4").exists()


def test_multiple_videos_without_main_video_error_names_all(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    main = source_root / "Movie A.mkv"
    main.write_bytes(b"a" * 1000)
    other = source_root / "Movie B.mkv"
    other.write_bytes(b"b" * 400)

    result = organize_movie(source_root, library_root, "Movie (2026)")

    assert result.files_placed == []
    assert result.extra_videos == []
    assert result.errors == [
        "Multiple videos found and no main video was designated: "
        "Movie A.mkv (1000 bytes), Movie B.mkv (400 bytes) — decide which is "
        "the main video (tokens, runtime, user preference) and pass it via "
        "--main-video; the other videos go to EXTRA"
    ]
    assert not library_root.exists()
    assert main.exists() and other.exists()


def test_main_video_mismatch_lists_present_videos(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie A.mkv").write_bytes(b"a" * 100)
    (source_root / "Movie B.mkv").write_bytes(b"b" * 100)

    result = organize_movie(source_root, library_root, "Movie (2026)", main_video="Movie C.mkv")

    assert result.files_placed == []
    assert result.errors == [
        "--main-video 'Movie C.mkv' does not match exactly one video in the "
        "source tree; videos present: Movie A.mkv, Movie B.mkv"
    ]
    assert not library_root.exists()


def test_dry_run_reports_extra_videos_without_moving(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Movie.mkv").write_bytes(b"m" * 1000)
    trailer = source_root / "trailer.mp4"
    trailer.write_bytes(b"t" * 100)

    result = organize_movie(
        source_root, library_root, "Movie (2026)", dry_run=True, main_video="Movie.mkv"
    )

    assert result.errors == []
    assert result.extra_videos == ["trailer.mp4"]
    assert not library_root.exists()
    assert trailer.exists()


def test_subtitle_collisions_reported(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")
    traditional = source_root / "Movie.cht.srt"
    traditional.write_text("trad", encoding="utf-8")
    canonical = source_root / "Movie.zh-hant.srt"
    canonical.write_text("canonical", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    destination = library_root / "Movie (2026)" / "Movie.mkv"
    assert result.subtitle_collisions == [
        {
            "video": destination,
            "sources": [traditional, canonical],
            "normalized": "Movie.zh-hant.srt",
        }
    ]
    assert result.subtitle_errors == []
    assert result.subtitles_placed == [
        (traditional, library_root / "Movie (2026)" / "Movie.zh-hant.srt")
    ]
    assert result.skipped == [canonical]
    assert canonical.exists()


def test_vobsub_pair_beside_video_placed_and_counts_as_sidecar(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")
    idx = source_root / "Movie.chs.idx"
    idx.write_text("idx", encoding="utf-8")
    sub = source_root / "Movie.chs.sub"
    sub.write_text("sub", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    movie_dir = library_root / "Movie (2026)"
    assert result.errors == []
    assert result.subtitle_errors == []
    assert result.subtitles_placed == [
        (idx, movie_dir / "Movie.zh-hans.idx"),
        (sub, movie_dir / "Movie.zh-hans.sub"),
    ]
    assert result.subtitle_states == [(movie_dir / "Movie.mkv", "verified")]
    assert not (movie_dir / "EXTRA").exists()


def test_subtitle_locale_notes_reported(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Movie.mkv"
    video.write_bytes(b"media")
    subtitle = source_root / "Movie.chs&eng.srt"
    subtitle.write_text("sub", encoding="utf-8")

    result = organize_movie(source_root, library_root, "Movie (2026)")

    destination = library_root / "Movie (2026)" / "Movie.mkv"
    assert result.subtitle_locale_notes == [
        {"video": destination, "note": "ambiguous_multi_language"}
    ]
