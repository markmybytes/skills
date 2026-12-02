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


def test_hardlink_places_video_and_nfo(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    source = source_root / "Show - 01.mkv"
    source.write_bytes(b"media")

    result = organize_mapped_series(
        source_root,
        library_root,
        from_dict(_episode_map()),
        transfer_mode="hardlink",
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / source.name
    assert result.errors == []
    assert result.files_placed == [(source, destination)]
    assert source.exists()
    assert source.samefile(destination)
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
        transfer_mode="hardlink",
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02"
    assert result.errors == []
    assert result.subtitles.placed == [(subtitle, destination / subtitle.name)]
    assert subtitle.samefile(destination / subtitle.name)
