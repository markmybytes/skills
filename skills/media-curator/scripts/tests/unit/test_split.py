"""Unit tests for splitting a multi-item staging root."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from media_curator.features.split import (
    SplitPlanError,
    load_split_plan,
    split_staging,
)


def _write_plan(tmp_path: Path, value: object) -> Path:
    path = tmp_path / "split-plan.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


class TestLoadSplitPlan:
    """Tests for split plan structural validation."""

    def test_loads_valid_plan(self, tmp_path: Path) -> None:
        plan_path = _write_plan(
            tmp_path,
            {"items": [{"name": "Item Folder", "files": ["MovieA/MovieA.mkv", "MovieA/Sub.srt"]}]},
        )

        plan = load_split_plan(plan_path)

        assert plan == {
            "items": [{"name": "Item Folder", "files": ["MovieA/MovieA.mkv", "MovieA/Sub.srt"]}]
        }

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(SplitPlanError, match="cannot read split plan"):
            load_split_plan(tmp_path / "absent.json")

    def test_invalid_json_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.json"
        path.write_text("{not json", encoding="utf-8")

        with pytest.raises(SplitPlanError, match="cannot read split plan"):
            load_split_plan(path)

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param([], id="not-object"),
            pytest.param({}, id="missing-items"),
            pytest.param({"items": []}, id="empty-items"),
            pytest.param({"items": "x"}, id="items-not-array"),
            pytest.param({"items": ["x"]}, id="item-not-object"),
            pytest.param({"items": [{"files": ["a.mkv"]}]}, id="missing-name"),
            pytest.param({"items": [{"name": "", "files": ["a.mkv"]}]}, id="empty-name"),
            pytest.param({"items": [{"name": "   ", "files": ["a.mkv"]}]}, id="blank-name"),
            pytest.param({"items": [{"name": 5, "files": ["a.mkv"]}]}, id="name-not-string"),
            pytest.param({"items": [{"name": "Item"}]}, id="missing-files"),
            pytest.param({"items": [{"name": "Item", "files": []}]}, id="empty-files"),
            pytest.param({"items": [{"name": "Item", "files": "a.mkv"}]}, id="files-not-array"),
            pytest.param({"items": [{"name": "Item", "files": [5]}]}, id="file-not-string"),
            pytest.param({"items": [{"name": "Item", "files": [""]}]}, id="empty-file"),
            pytest.param({"items": [{"name": "..", "files": ["a.mkv"]}]}, id="dot-dot-name"),
            pytest.param({"items": [{"name": ".", "files": ["a.mkv"]}]}, id="dot-name"),
            pytest.param({"items": [{"name": "A/B", "files": ["a.mkv"]}]}, id="slash-name"),
            pytest.param({"items": [{"name": "A\\B", "files": ["a.mkv"]}]}, id="backslash-name"),
            pytest.param({"items": [{"name": "CON", "files": ["a.mkv"]}]}, id="device-name"),
            pytest.param(
                {"items": [{"name": "Item.", "files": ["a.mkv"]}]}, id="trailing-dot-name"
            ),
            pytest.param({"items": [{"name": "Item?", "files": ["a.mkv"]}]}, id="reserved-name"),
        ],
    )
    def test_invalid_structure_raises(self, tmp_path: Path, value: object) -> None:
        plan_path = _write_plan(tmp_path, value)

        with pytest.raises(SplitPlanError):
            load_split_plan(plan_path)

    @pytest.mark.parametrize(
        "file_path",
        [
            pytest.param("/abs/a.mkv", id="posix-absolute"),
            pytest.param("\\abs\\a.mkv", id="backslash-absolute"),
            pytest.param("C:/abs/a.mkv", id="drive-path"),
            pytest.param("../a.mkv", id="parent-traversal"),
            pytest.param("a/../b.mkv", id="inner-traversal"),
            pytest.param("a\\b.mkv", id="backslash"),
            pytest.param("a\x00b.mkv", id="nul"),
        ],
    )
    def test_unsafe_file_path_raises(self, tmp_path: Path, file_path: str) -> None:
        plan_path = _write_plan(tmp_path, {"items": [{"name": "Item", "files": [file_path]}]})

        with pytest.raises(SplitPlanError, match="safe relative path"):
            load_split_plan(plan_path)


class TestSplitStaging:
    """Tests for splitting staged files into per-item directories."""

    def test_moves_files_into_item_directories(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        (staging / "MovieA").mkdir(parents=True)
        movie_a = staging / "MovieA" / "MovieA.mkv"
        movie_a.write_bytes(b"movie-a")
        sub_a = staging / "MovieA" / "Subs" / "MovieA.srt"
        sub_a.parent.mkdir()
        sub_a.write_bytes(b"sub-a")
        (staging / "MovieB").mkdir()
        movie_b = staging / "MovieB" / "MovieB.mkv"
        movie_b.write_bytes(b"movie-b")
        stray = staging / "readme.txt"
        stray.write_bytes(b"untouched")
        plan = {
            "items": [
                {
                    "name": "Movie A (2020)",
                    "files": ["MovieA/MovieA.mkv", "MovieA/Subs/MovieA.srt"],
                },
                {"name": "Movie B (2021)", "files": ["MovieB/MovieB.mkv"]},
            ]
        }

        result = split_staging(staging, plan)

        a_dest = staging / "_items" / "Movie A (2020)"
        b_dest = staging / "_items" / "Movie B (2021)"
        assert result.errors == []
        assert result.planned == 3
        assert [item.name for item in result.items] == ["Movie A (2020)", "Movie B (2021)"]
        assert result.items[0].destination == a_dest
        assert result.items[0].files_moved == [
            a_dest / "MovieA" / "MovieA.mkv",
            a_dest / "MovieA" / "Subs" / "MovieA.srt",
        ]
        assert result.items[1].files_moved == [b_dest / "MovieB" / "MovieB.mkv"]
        assert (a_dest / "MovieA" / "MovieA.mkv").read_bytes() == b"movie-a"
        assert (a_dest / "MovieA" / "Subs" / "MovieA.srt").read_bytes() == b"sub-a"
        assert (b_dest / "MovieB" / "MovieB.mkv").read_bytes() == b"movie-b"
        assert not movie_a.exists()
        assert not sub_a.exists()
        assert not movie_b.exists()
        assert stray.read_bytes() == b"untouched"

    def test_missing_file_aborts_without_moving(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "MovieA.mkv"
        video.write_bytes(b"movie-a")
        plan = {
            "items": [
                {"name": "Movie A", "files": ["MovieA.mkv"]},
                {"name": "Movie B", "files": ["Missing/MovieB.mkv"]},
            ]
        }

        result = split_staging(staging, plan)

        assert result.errors == ["Planned file not found: Missing/MovieB.mkv"]
        assert result.items == []
        assert result.planned == 2
        assert video.exists()
        assert not (staging / "_items").exists()

    def test_duplicate_file_across_items_errors(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "Movie.mkv"
        video.write_bytes(b"movie")
        plan = {
            "items": [
                {"name": "One", "files": ["Movie.mkv"]},
                {"name": "Two", "files": ["Movie.mkv"]},
            ]
        }

        result = split_staging(staging, plan)

        assert any("Duplicate file in split plan" in error for error in result.errors)
        assert video.exists()
        assert not (staging / "_items").exists()

    def test_duplicate_item_name_errors(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        (staging / "A.mkv").write_bytes(b"a")
        (staging / "B.mkv").write_bytes(b"b")
        plan = {
            "items": [
                {"name": "Same", "files": ["A.mkv"]},
                {"name": "same", "files": ["B.mkv"]},
            ]
        }

        result = split_staging(staging, plan)

        assert any("Duplicate item name" in error for error in result.errors)
        assert (staging / "A.mkv").exists()
        assert (staging / "B.mkv").exists()

    def test_item_without_video_errors(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        sub = staging / "Only.srt"
        sub.write_bytes(b"sub")
        plan = {"items": [{"name": "Subs Only", "files": ["Only.srt"]}]}

        result = split_staging(staging, plan)

        assert result.errors == ["Item has no video file: Subs Only"]
        assert sub.exists()
        assert not (staging / "_items").exists()

    def test_escape_path_in_plan_errors(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        outside = tmp_path / "outside.mkv"
        outside.write_bytes(b"outside")
        plan = {"items": [{"name": "Escape", "files": ["../outside.mkv"]}]}

        result = split_staging(staging, plan)

        assert result.errors
        assert outside.exists()
        assert not (staging / "_items").exists()

    def test_existing_items_file_collision_errors(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "Movie.mkv"
        video.write_bytes(b"movie")
        (staging / "_items").write_bytes(b"blocker")
        plan = {"items": [{"name": "Movie", "files": ["Movie.mkv"]}]}

        result = split_staging(staging, plan)

        assert any("Staging namespace collision" in error for error in result.errors)
        assert video.exists()
        assert (staging / "_items").read_bytes() == b"blocker"

    def test_existing_unrelated_items_dir_errors(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "Movie.mkv"
        video.write_bytes(b"movie")
        (staging / "_items").mkdir()
        (staging / "_items" / "other.txt").write_bytes(b"other")
        plan = {"items": [{"name": "Movie", "files": ["Movie.mkv"]}]}

        result = split_staging(staging, plan)

        assert any("Staging namespace collision" in error for error in result.errors)
        assert video.exists()

    def test_existing_same_size_destination_is_skipped(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "Movie.mkv"
        video.write_bytes(b"movie")
        existing = staging / "_items" / "Movie" / "Movie.mkv"
        existing.parent.mkdir(parents=True)
        existing.write_bytes(b"MOVIE")
        plan = {"items": [{"name": "Movie", "files": ["Movie.mkv"]}]}

        result = split_staging(staging, plan)

        assert result.errors == []
        assert result.items[0].files_moved == []
        assert result.items[0].files_skipped == [existing]
        assert video.read_bytes() == b"movie"
        assert existing.read_bytes() == b"MOVIE"

    def test_existing_different_size_destination_aborts_all(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "A.mkv"
        video.write_bytes(b"a")
        other = staging / "B.mkv"
        other.write_bytes(b"b")
        existing = staging / "_items" / "A" / "A.mkv"
        existing.parent.mkdir(parents=True)
        existing.write_bytes(b"diff-size")
        plan = {
            "items": [
                {"name": "A", "files": ["A.mkv"]},
                {"name": "B", "files": ["B.mkv"]},
            ]
        }

        result = split_staging(staging, plan)

        assert any("Destination exists with different size" in error for error in result.errors)
        assert result.items == []
        assert video.read_bytes() == b"a"
        assert other.read_bytes() == b"b"
        assert not (staging / "_items" / "B").exists()

    def test_dry_run_makes_no_changes(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "Movie.mkv"
        video.write_bytes(b"movie")
        plan = {"items": [{"name": "Movie", "files": ["Movie.mkv"]}]}

        result = split_staging(staging, plan, dry_run=True)

        dest = staging / "_items" / "Movie" / "Movie.mkv"
        assert result.errors == []
        assert result.items[0].files_moved == [dest]
        assert video.read_bytes() == b"movie"
        assert not (staging / "_items").exists()

    def test_copy_mode_retains_source(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        video = staging / "Movie.mkv"
        video.write_bytes(b"movie")
        plan = {"items": [{"name": "Movie", "files": ["Movie.mkv"]}]}

        result = split_staging(staging, plan, copy=True)

        dest = staging / "_items" / "Movie" / "Movie.mkv"
        assert result.errors == []
        assert dest.read_bytes() == b"movie"
        assert video.read_bytes() == b"movie"

    def test_invalid_plan_returns_error_result(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()

        result = split_staging(staging, {"items": []})

        assert result.errors == ["items must be a non-empty array"]
        assert result.items == []
        assert result.planned == 0

    def test_missing_staging_root_errors(self, tmp_path: Path) -> None:
        plan = {"items": [{"name": "Movie", "files": ["Movie.mkv"]}]}

        result = split_staging(tmp_path / "absent", plan)

        assert result.errors == [f"Staging root not found: {tmp_path / 'absent'}"]
        assert result.planned == 1

    def test_to_dict_is_json_serializable(self, tmp_path: Path) -> None:
        staging = tmp_path / "staging"
        staging.mkdir()
        (staging / "Movie.mkv").write_bytes(b"movie")
        plan = {"items": [{"name": "Movie", "files": ["Movie.mkv"]}]}

        result = split_staging(staging, plan, dry_run=True)

        payload = result.to_dict()
        encoded = json.loads(json.dumps(payload))
        assert encoded["planned"] == 1
        assert encoded["errors"] == []
        assert encoded["items"] == [
            {
                "name": "Movie",
                "destination": str(staging.resolve() / "_items" / "Movie"),
                "files_moved": [str(staging.resolve() / "_items" / "Movie" / "Movie.mkv")],
                "files_skipped": [],
            }
        ]
