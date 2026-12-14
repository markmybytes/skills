"""Tests for mapping-aware media placement."""

from __future__ import annotations

from pathlib import Path

from media_curator.features.organize.mapped import organize_mapped_series
from media_curator.mapping import from_dict


def _episode_map(season: int = 2, episode: int = 3) -> object:
    return {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [
            {
                "file": "Show - 01.mkv",
                "season": season,
                "episode": episode,
                "title": "Episode",
            }
        ],
    }


def test_move_places_video_and_nfo(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    source = source_root / "Show - 01.mkv"
    source.write_bytes(b"media")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map()),
        transfer_mode="move",
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / source.name
    assert result.errors == []
    assert result.files_placed == [(source, destination)]
    assert not source.exists()
    assert destination.is_file()
    assert destination.with_suffix(".nfo").exists()


def test_dry_run_does_not_create_files(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map()),
        dry_run=True,
    )

    assert result.errors == []
    assert not library_root.exists()


def test_conflict_blocks_all_moves(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    source = source_root / "Show - 01.mkv"
    source.write_bytes(b"new")
    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / source.name
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"old")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.files_placed == []
    assert result.errors == [f"Destination conflict: {destination}"]
    assert destination.read_bytes() == b"old"


def test_special_uses_season_zero(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map(season=0, episode=2)),
        transfer_mode="copy",
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 00" / "Show - 01.mkv"
    assert result.errors == []
    assert destination.exists()


def test_organizer_places_paired_subtitle(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Show - 01.mkv"
    video.write_bytes(b"media")
    subtitle = source_root / "Show - 01.cht.srt"
    subtitle.write_text("subtitle", encoding="utf-8")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map()),
        transfer_mode="move",
        place_subtitles=True,
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02"
    assert result.errors == []
    assert result.subtitles.placed == [(subtitle, destination / subtitle.name)]
    assert not subtitle.exists()
    assert (destination / subtitle.name).is_file()


def test_extras_archived_and_artwork_stays_at_series_root(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "Featurettes").mkdir(parents=True)
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    poster = source_root / "poster.jpg"
    poster.write_bytes(b"poster")
    info = source_root / "Featurettes" / "info.txt"
    info.write_text("extras", encoding="utf-8")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map()),
        transfer_mode="move",
    )

    series_dir = library_root / "Show (2026) [tmdbid-123]"
    assert result.errors == []
    assert (series_dir / "poster.jpg").read_bytes() == b"poster"
    assert (series_dir / "EXTRA" / "Featurettes" / "info.txt").read_text(encoding="utf-8") == (
        "extras"
    )
    assert dict(result.extras)[poster] == series_dir / "poster.jpg"
    assert dict(result.extras)[info] == series_dir / "EXTRA" / "Featurettes" / "info.txt"


def test_subs_tree_is_left_for_subtitle_stage(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    subtitle = source_root / "subs" / "Show - 01.eng.srt"
    subtitle.write_text("subtitle", encoding="utf-8")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    series_dir = library_root / "Show (2026) [tmdbid-123]"
    assert result.errors == []
    assert subtitle.exists()
    assert not (series_dir / "EXTRA").exists()
    assert result.extras == []


def test_existing_episode_nfo_stays_beside_video(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    nfo = source_root / "Show - 01.nfo"
    nfo.write_text("source nfo", encoding="utf-8")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), transfer_mode="move"
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / "Show - 01.mkv"
    destination_nfo = destination.with_suffix(".nfo")
    assert result.errors == []
    assert destination_nfo.read_text(encoding="utf-8") == "source nfo"
    assert not nfo.exists()
    assert not (library_root / "Show (2026) [tmdbid-123]" / "EXTRA").exists()
    assert result.nfos.skipped == [destination_nfo]


def test_generate_nfo_false_skips_only_nfo(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Show - 01.mkv"
    video.write_bytes(b"media")
    subtitle = source_root / "Show - 01.cht.srt"
    subtitle.write_text("subtitle", encoding="utf-8")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map()),
        transfer_mode="move",
        generate_nfo=False,
        place_subtitles=True,
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / video.name
    assert result.errors == []
    assert result.files_placed == [(video, destination)]
    assert result.subtitles.placed == [(subtitle, destination.parent / subtitle.name)]
    assert not destination.with_suffix(".nfo").exists()
    assert result.nfos.created == []
    assert result.nfos.updated == []
    assert result.nfos.skipped == []


def test_place_subtitles_false_leaves_subtitles_for_standalone_task(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    (source_root / "release").mkdir()
    video = source_root / "Show - 01.mkv"
    video.write_bytes(b"media")
    sidecar = source_root / "Show - 01.cht.srt"
    sidecar.write_text("sidecar", encoding="utf-8")
    nested = source_root / "release" / "Show - 01_jpn.ass"
    nested.write_text("nested", encoding="utf-8")
    unpaired = source_root / "subs" / "Other.srt"
    unpaired.write_text("other", encoding="utf-8")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map()),
        transfer_mode="move",
        place_subtitles=False,
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / video.name
    assert result.errors == []
    assert result.files_placed == [(video, destination)]
    assert result.subtitles.placed == []
    assert result.subtitles.errors == []
    assert result.extras == []
    assert not (library_root / "Show (2026) [tmdbid-123]" / "EXTRA").exists()
    for subtitle in (sidecar, nested, unpaired):
        assert subtitle.exists()


def test_default_skips_subtitle_placement(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "subs").mkdir(parents=True)
    video = source_root / "Show - 01.mkv"
    video.write_bytes(b"media")
    sidecar = source_root / "Show - 01.cht.srt"
    sidecar.write_text("sidecar", encoding="utf-8")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), transfer_mode="move"
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / video.name
    assert result.errors == []
    assert result.files_placed == [(video, destination)]
    assert result.subtitles.placed == []
    assert not (destination.parent / sidecar.name).exists()
    assert sidecar.exists()


def test_dry_run_leaves_extras_and_artwork_in_place(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    poster = source_root / "poster.jpg"
    poster.write_bytes(b"poster")
    info = source_root / "info.txt"
    info.write_text("extras", encoding="utf-8")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), dry_run=True
    )

    series_dir = library_root / "Show (2026) [tmdbid-123]"
    assert result.errors == []
    assert dict(result.extras)[poster] == series_dir / "poster.jpg"
    assert dict(result.extras)[info] == series_dir / "EXTRA" / "info.txt"
    assert not library_root.exists()
    assert poster.exists() and info.exists()
