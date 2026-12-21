"""Tests for read-only tree diffing."""

from __future__ import annotations

from pathlib import Path

from media_curator.features.diff import diff_trees


def _make(root: Path, files: dict[str, int]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for rel, size in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x" * size)
    return root


def _entry(result: dict[str, object], path: str) -> dict[str, object]:
    files = result["files"]
    assert isinstance(files, list)
    for item in files:
        assert isinstance(item, dict)
        if item["path"] == path:
            return item
    raise AssertionError(f"missing entry {path}")


def test_identical_trees_are_duplicate_with_roles(tmp_path: Path) -> None:
    files = {
        "Show S01E01.mkv": 100,
        "Show S01E01.srt": 10,
        "Show S01E01.nfo": 5,
        "poster.jpg": 20,
        "notes.txt": 3,
    }
    a = _make(tmp_path / "a", files)
    b = _make(tmp_path / "b", files)

    result = diff_trees(a, b)

    assert result["verdict"] == "duplicate"
    assert _entry(result, "Show S01E01.mkv")["role"] == "video"
    assert _entry(result, "Show S01E01.srt")["role"] == "subtitle"
    assert _entry(result, "Show S01E01.nfo")["role"] == "nfo"
    assert _entry(result, "poster.jpg")["role"] == "artwork"
    assert _entry(result, "notes.txt")["role"] == "other"
    assert _entry(result, "Show S01E01.mkv")["status"] == "same"
    summary = result["summary"]
    assert isinstance(summary, dict)
    assert summary["same"] == 5
    assert summary["diff"] == 0
    assert summary["only_a"] == 0
    assert summary["only_b"] == 0


def test_main_video_size_difference_is_different_release(tmp_path: Path) -> None:
    a = _make(tmp_path / "a", {"Show S01E01.mkv": 100})
    b = _make(tmp_path / "b", {"Show S01E01.mkv": 200})

    result = diff_trees(a, b)

    assert result["verdict"] == "different_release"
    entry = _entry(result, "Show S01E01.mkv")
    assert entry["a_size"] == 100
    assert entry["b_size"] == 200
    assert entry["status"] == "diff"


def test_extra_main_video_gives_superset_and_subset(tmp_path: Path) -> None:
    a = _make(tmp_path / "a", {"Show S01E01.mkv": 100, "Show S01E02.mkv": 100})
    b = _make(tmp_path / "b", {"Show S01E01.mkv": 100})

    assert diff_trees(a, b)["verdict"] == "superset"
    assert diff_trees(b, a)["verdict"] == "subset"


def test_disjoint_main_videos_are_incomparable(tmp_path: Path) -> None:
    a = _make(tmp_path / "a", {"Show S01E01.mkv": 100})
    b = _make(tmp_path / "b", {"Show S02E01.mkv": 100})

    result = diff_trees(a, b)

    assert result["verdict"] == "incomparable"
    assert _entry(result, "Show S01E01.mkv")["status"] == "only_a"
    assert _entry(result, "Show S01E01.mkv")["b_size"] is None
    assert _entry(result, "Show S02E01.mkv")["status"] == "only_b"
    assert _entry(result, "Show S02E01.mkv")["a_size"] is None


def test_non_video_extras_do_not_change_verdict(tmp_path: Path) -> None:
    a = _make(tmp_path / "a", {"Show S01E01.mkv": 100, "Show S01E01.nfo": 5})
    b = _make(tmp_path / "b", {"Show S01E01.mkv": 100})

    result = diff_trees(a, b)

    assert result["verdict"] == "duplicate"
    assert _entry(result, "Show S01E01.nfo")["status"] == "only_a"


def test_nested_paths_use_posix_relative_paths(tmp_path: Path) -> None:
    a = _make(tmp_path / "a", {"Season 1/Show S01E01.mkv": 10})
    b = _make(tmp_path / "b", {"Season 1/Show S01E01.mkv": 10})

    result = diff_trees(a, b)

    assert result["verdict"] == "duplicate"
    assert _entry(result, "Season 1/Show S01E01.mkv")["status"] == "same"
