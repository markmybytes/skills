"""Tests for mapping-aware media placement."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import media_curator.features.organize.mapped as mapped_module
import media_curator.features.organize.movie as movie_module
from media_curator.features.organize.mapped import organize_mapped_series
from media_curator.features.subtitles.mapped import MappedSubtitleResult
from media_curator.mapping import from_dict


def _episode_map(season: int = 2, episode: int = 3, file: str = "Show - 01.mkv") -> object:
    return {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [
            {
                "file": file,
                "season": season,
                "episode": episode,
                "title": "Episode",
            }
        ],
    }


def _series_season(library_root: Path) -> Path:
    return library_root / "Show (2026) [tmdbid-123]" / "Season 02"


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
    assert result.subtitles.placed == [(subtitle, destination / "Show - 01.zh-hant.srt")]
    assert not subtitle.exists()
    assert (destination / "Show - 01.zh-hant.srt").is_file()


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
    assert result.subtitles.placed == []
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
    assert result.subtitles.placed == [(subtitle, destination.parent / "Show - 01.zh-hant.srt")]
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


def test_default_places_sidecar_subtitle(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Show - 01.mkv"
    video.write_bytes(b"media")
    sidecar = source_root / "Show - 01.cht.srt"
    sidecar.write_text("sidecar", encoding="utf-8")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), transfer_mode="move"
    )

    destination = library_root / "Show (2026) [tmdbid-123]" / "Season 02" / video.name
    normalized = destination.parent / "Show - 01.zh-hant.srt"
    assert result.errors == []
    assert result.files_placed == [(video, destination)]
    assert result.subtitles.placed == [(sidecar, normalized)]
    assert not sidecar.exists()
    assert normalized.is_file()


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


def test_part_file_blocks_organize_before_any_move(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "nested").mkdir(parents=True)
    video = source_root / "Show - 01.mkv"
    video.write_bytes(b"media")
    part = source_root / "nested" / "Show - 02.mkv.part"
    part.write_bytes(b"partial")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.files_placed == []
    assert result.errors == [
        (
            "Partial staging file blocks organize: nested/Show - 02.mkv.part. "
            "Treated as an interrupted staging transfer; inspect it, then delete it "
            "or rename it explicitly if it is a legitimately named file."
        )
    ]
    assert not library_root.exists()
    assert video.exists() and part.exists()


def test_part_preflight_runs_before_planning(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    part = source_root / "Show - 01.mkv.part"
    part.write_bytes(b"partial")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.files_placed == []
    assert result.errors == [
        (
            "Partial staging file blocks organize: Show - 01.mkv.part. Treated as an interrupted "
            "staging transfer; inspect it, then delete it or rename it explicitly if it is "
            "a legitimately named file."
        )
    ]
    assert part.exists()


def test_source_missing_and_destination_missing_is_error(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.files_placed == []
    assert result.already_placed == []
    assert result.errors == ["Mapped video does not exist: Show - 01.mkv"]


def test_already_placed_repairs_nfo_and_subtitles_from_staging(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    destination = _series_season(library_root) / "Show - 01.mkv"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"media")
    sidecar = source_root / "Show - 01.cht.srt"
    sidecar.write_text("subtitle", encoding="utf-8")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.errors == []
    assert result.files_placed == []
    assert result.already_placed == [(source_root / "Show - 01.mkv", destination)]
    assert destination.with_suffix(".nfo").exists()
    assert result.nfos.created == [destination.with_suffix(".nfo")]
    normalized = destination.parent / "Show - 01.zh-hant.srt"
    assert result.subtitles.placed == [(sidecar, normalized)]
    assert not sidecar.exists()
    assert normalized.is_file()
    assert result.extras == []
    assert not (destination.parent.parent / "EXTRA").exists()
    assert result.subtitle_states == [(destination, "verified")]


def test_already_placed_keeps_existing_nfo(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    destination = _series_season(library_root) / "Show - 01.mkv"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"media")
    nfo = destination.with_suffix(".nfo")
    nfo.write_text("old", encoding="utf-8")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.errors == []
    assert nfo.read_text(encoding="utf-8") == "old"
    assert result.nfos.skipped == [nfo]


def test_already_placed_dry_run_reports_without_writing(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    destination = _series_season(library_root) / "Show - 01.mkv"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"media")
    sidecar = source_root / "Show - 01.cht.srt"
    sidecar.write_text("subtitle", encoding="utf-8")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), dry_run=True
    )

    assert result.errors == []
    assert result.files_placed == []
    assert result.already_placed == [(source_root / "Show - 01.mkv", destination)]
    assert result.subtitles.placed == [(sidecar, destination.parent / "Show - 01.zh-hant.srt")]
    assert result.nfos.created == [destination.with_suffix(".nfo")]
    assert result.extras == []
    assert sidecar.exists()
    assert not destination.with_suffix(".nfo").exists()
    assert not (destination.parent.parent / "EXTRA").exists()


def test_already_placed_respects_generate_nfo_false(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    destination = _series_season(library_root) / "Show - 01.mkv"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"media")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), generate_nfo=False
    )

    assert result.errors == []
    assert result.already_placed == [(source_root / "Show - 01.mkv", destination)]
    assert not destination.with_suffix(".nfo").exists()


def test_casefold_destination_conflict_blocks(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    video = source_root / "Show - 01.mkv"
    video.write_bytes(b"new")
    existing = _series_season(library_root) / "show - 01.mkv"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"old")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.files_placed == []
    assert len(result.errors) == 1
    assert result.errors[0].casefold() == f"Destination conflict: {existing}".casefold()
    assert video.exists()


def test_casefold_already_placed_finds_case_variant_destination(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    existing = _series_season(library_root) / "show - 01.mkv"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"media")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.errors == []
    assert len(result.already_placed) == 1
    assert result.already_placed[0][1].name.casefold() == existing.name.casefold()
    assert existing.read_bytes() == b"media"


def test_intra_batch_casefold_conflict_blocks_all_moves(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    episode_map = {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [
            {"file": "Show - 01.mkv", "season": 2, "episode": 3, "title": "A"},
            {"file": "show - 01.mkv", "season": 2, "episode": 4, "title": "B"},
        ],
    }

    result = organize_mapped_series(source_root, library_root, from_dict(episode_map))

    first = _series_season(library_root) / "Show - 01.mkv"
    assert result.files_placed == []
    assert result.errors == [f"Destination conflict: {first}"]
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
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    monkeypatch.setattr(movie_module, "subtitle_track_state", lambda _path: track)

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    destination = _series_season(library_root) / "Show - 01.mkv"
    assert result.errors == []
    assert result.subtitle_states == [(destination, expected)]


def test_subtitle_state_reads_interim_reason_without_embedded_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    monkeypatch.setattr(
        movie_module,
        "subtitle_track_state",
        lambda _path: SimpleNamespace(state="verified", reason="embedded streams: 3"),
    )

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    destination = _series_season(library_root) / "Show - 01.mkv"
    assert result.errors == []
    assert result.subtitle_states == [(destination, "verified")]


def test_sidecar_subtitles_force_verified_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    (source_root / "Show - 01.cht.srt").write_text("subtitle", encoding="utf-8")

    def _fail(_path: Path) -> object:
        raise AssertionError("track state must not be probed when a sidecar exists")

    monkeypatch.setattr(movie_module, "subtitle_track_state", _fail)
    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    destination = _series_season(library_root) / "Show - 01.mkv"
    assert result.errors == []
    assert result.subtitle_states == [(destination, "verified")]


@pytest.mark.parametrize(
    ("series_extra", "expected_language"),
    [
        pytest.param({}, None, id="absent"),
        pytest.param({"original_language": "ja"}, "ja", id="present"),
    ],
)
def test_series_passes_original_language_to_subtitle_placement(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    series_extra: dict[str, str],
    expected_language: str | None,
) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    seen: list[str | None] = []
    collision = {"video": "v", "sources": ["a", "b"], "normalized": "n"}

    def _fake(
        source_video: Path,
        destination_video: Path,
        *,
        dry_run: bool = False,
        transfer_mode: str = "move",
        original_language: str | None = None,
    ) -> MappedSubtitleResult:
        seen.append(original_language)
        return MappedSubtitleResult(placed=[], errors=[], subtitle_collisions=[collision])

    monkeypatch.setattr(mapped_module, "place_episode_subtitles", _fake)
    episode_map = {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123, **series_extra},
        "episodes": [{"file": "Show - 01.mkv", "season": 2, "episode": 3, "title": "Episode"}],
    }

    result = organize_mapped_series(
        source_root, library_root, from_dict(episode_map), transfer_mode="move"
    )

    assert result.errors == []
    assert seen == [expected_language]
    assert result.subtitle_collisions == [collision]


def test_unmapped_video_blocks_all_moves(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    (source_root / "EXTRA").mkdir(parents=True)
    mapped_video = source_root / "Show - 01.mkv"
    mapped_video.write_bytes(b"media")
    stray = source_root / "stray.mkv"
    stray.write_bytes(b"stray")
    nested = source_root / "EXTRA" / "junk.mkv"
    nested.write_bytes(b"junk")

    result = organize_mapped_series(source_root, library_root, from_dict(_episode_map()))

    assert result.files_placed == []
    assert len(result.errors) == 1
    assert "Unmapped video blocks organize" in result.errors[0]
    assert "stray.mkv" in result.errors[0]
    assert "EXTRA/junk.mkv" in result.errors[0]
    assert not library_root.exists()
    assert mapped_video.exists() and stray.exists() and nested.exists()


def test_all_mapped_videos_organize_unchanged(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"one")
    episode_map = {
        "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
        "episodes": [
            {"file": "Show - 01.mkv", "season": 1, "episode": 1, "title": "One"},
        ],
    }

    result = organize_mapped_series(
        source_root, library_root, from_dict(episode_map), transfer_mode="move"
    )

    assert result.errors == []
    assert len(result.files_placed) == 1


def test_zh_original_series_resolves_bilingual_subtitles_to_english(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    subtitle = source_root / "Show - 01.cht&eng.srt"
    subtitle.write_text("sub", encoding="utf-8")
    episode_map = {
        "series": {
            "title": "Show",
            "year": 2026,
            "tmdb_id": 123,
            "original_language": "zh",
        },
        "episodes": [{"file": "Show - 01.mkv", "season": 2, "episode": 3, "title": "Episode"}],
    }

    result = organize_mapped_series(
        source_root, library_root, from_dict(episode_map), transfer_mode="move"
    )

    destination = _series_season(library_root) / "Show - 01.en.srt"
    assert result.errors == []
    assert result.subtitles.placed == [(subtitle, destination)]
    assert destination.is_file()


def test_series_surfaces_subtitle_collisions(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    traditional = source_root / "Show - 01.cht.srt"
    traditional.write_text("trad", encoding="utf-8")
    canonical = source_root / "Show - 01.zh-hant.srt"
    canonical.write_text("canonical", encoding="utf-8")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), transfer_mode="move"
    )

    assert len(result.subtitle_collisions) == 1
    collision = result.subtitle_collisions[0]
    assert str(collision["normalized"]).endswith("Show - 01.zh-hant.srt")
    sources = collision["sources"]
    assert isinstance(sources, list)
    assert {Path(str(source)).name for source in sources} == {
        "Show - 01.cht.srt",
        "Show - 01.zh-hant.srt",
    }


def test_lone_vobsub_half_reported_unpaired_and_not_swept_to_extra(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    lone = source_root / "Show - 01.chs.idx"
    lone.write_text("idx", encoding="utf-8")

    result = organize_mapped_series(
        source_root, library_root, from_dict(_episode_map()), transfer_mode="move"
    )

    series_dir = library_root / "Show (2026) [tmdbid-123]"
    assert result.errors == []
    assert result.subtitles.placed == []
    assert result.subtitles.unpaired == [lone]
    assert result.extras == []
    assert lone.exists()
    assert not (series_dir / "EXTRA").exists()


def test_series_aggregates_subtitle_locale_notes(tmp_path: Path) -> None:
    source_root = tmp_path / "downloads"
    library_root = tmp_path / "library"
    source_root.mkdir()
    (source_root / "Show - 01.mkv").write_bytes(b"media")
    (source_root / "Show - 01.jpn.srt").write_text("sub", encoding="utf-8")
    episode_map = {
        "series": {
            "title": "Show",
            "year": 2026,
            "tmdb_id": 123,
            "original_language": "ja",
        },
        "episodes": [{"file": "Show - 01.mkv", "season": 2, "episode": 3, "title": "Episode"}],
    }

    result = organize_mapped_series(
        source_root, library_root, from_dict(episode_map), transfer_mode="move"
    )

    destination = _series_season(library_root) / "Show - 01.mkv"
    assert result.errors == []
    assert result.subtitle_locale_notes == [
        {"video": destination, "note": "native_only_possible_sdh"}
    ]
    assert (destination.parent / "Show - 01.ja.srt").is_file()
