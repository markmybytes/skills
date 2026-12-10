"""Unit tests for candidate replacement."""

from pathlib import Path

import pytest

from media_curator.features.replace import promote_candidate, replace_candidate


def _make_show(root: Path, files: dict[str, str]) -> Path:
    """Create a show tree from relative path -> content pairs."""
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def test_inherits_missing_target_files(tmp_path: Path) -> None:
    """Metadata missing from the candidate is copied in from the target."""
    target = "Old Show"
    candidate = _make_show(tmp_path / "candidate", {"Season 01/old-s01e01.mkv": "new video"})
    target_root = _make_show(
        tmp_path / target,
        {
            "tvshow.nfo": "<tvshow/>",
            "poster.jpg": "poster",
            "Season 01/season.nfo": "<season/>",
            "Season 01/old-s01e01.nfo": "<episode/>",
        },
    )

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.errors == []
    assert len(result.inherited) == 4
    destination = tmp_path / target
    assert (destination / "tvshow.nfo").read_text(encoding="utf-8") == "<tvshow/>"
    assert (destination / "poster.jpg").read_text(encoding="utf-8") == "poster"
    assert (destination / "Season 01/old-s01e01.nfo").exists()
    assert (destination / "Season 01/old-s01e01.mkv").exists()


def test_does_not_overwrite_candidate_files(tmp_path: Path) -> None:
    """Candidate files win over target files at the same relative path."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "candidate"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "target"})

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.errors == []
    assert result.inherited == []
    assert (tmp_path / "target" / "tvshow.nfo").read_text(encoding="utf-8") == "candidate"


def test_series_swap(tmp_path: Path) -> None:
    """Series scope backs up the old show and promotes the candidate."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old"})

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.errors == []
    assert not candidate.exists()
    assert (tmp_path / "target" / "tvshow.nfo").read_text(encoding="utf-8") == "new"
    backup = result.backup
    assert backup is not None
    assert backup.parent == tmp_path
    assert backup.name.startswith("target.backup-")
    assert (backup / "tvshow.nfo").read_text(encoding="utf-8") == "old"


def test_season_swap(tmp_path: Path) -> None:
    """Season scope backs up only that season and moves the candidate season in."""
    candidate = _make_show(tmp_path / "candidate", {"Season 02/new.mkv": "new"})
    target_root = _make_show(
        tmp_path / "target", {"Season 01/keep.mkv": "keep", "Season 02/old.mkv": "old"}
    )

    result = replace_candidate(
        candidate, target_root, scope="season", season=2, allow_partial_replacement=True
    )

    assert result.errors == []
    assert result.destination == target_root / "Season 02"
    assert (target_root / "Season 02" / "new.mkv").exists()
    assert not (target_root / "Season 02" / "old.mkv").exists()
    assert (target_root / "Season 01" / "keep.mkv").exists()
    backup = result.backup
    assert backup is not None
    assert backup.name.startswith("Season 02.backup-")
    assert (backup / "old.mkv").read_text(encoding="utf-8") == "old"


def test_season_scope_inherits_show_level_metadata(tmp_path: Path) -> None:
    """Season replacement pulls missing tvshow.nfo and artwork from the show root."""
    candidate = _make_show(tmp_path / "candidate", {"Season 02/new.mkv": "new"})
    target_root = _make_show(
        tmp_path / "target",
        {
            "tvshow.nfo": "<tvshow/>",
            "poster.jpg": "poster",
            "Season 02/old.mkv": "old",
            "Season 01/old-s01e01.nfo": "<other episode/>",
        },
    )

    result = replace_candidate(
        candidate, target_root, scope="season", season=2, allow_partial_replacement=True
    )

    assert result.errors == []
    assert (target_root / "tvshow.nfo").read_text(encoding="utf-8") == "<tvshow/>"
    assert (target_root / "poster.jpg").read_text(encoding="utf-8") == "poster"
    assert [p.name for p in target_root.glob("*.nfo")] == ["tvshow.nfo"]
    assert len(list(target_root.glob("Season 02.backup-*"))) == 1


def test_backup_retained(tmp_path: Path) -> None:
    """The backup directory is left on disk after a successful swap."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old"})

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.errors == []
    assert result.backup is not None
    assert result.backup.is_dir()
    assert {p.name for p in tmp_path.iterdir()} == {result.backup.name, "target"}


def test_dry_run_makes_no_writes(tmp_path: Path) -> None:
    """Dry-run reports planned inheritance and backup without touching disk."""
    candidate = _make_show(tmp_path / "candidate", {"extra.mkv": "video"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old", "poster.png": "art"})

    result = replace_candidate(candidate, target_root, scope="series", dry_run=True)

    assert result.errors == []
    assert len(result.inherited) == 2
    assert result.backup is not None
    assert result.backup.name.startswith("target.backup-")
    assert result.destination == target_root
    assert not (candidate / "tvshow.nfo").exists()
    assert (target_root / "tvshow.nfo").read_text(encoding="utf-8") == "old"
    assert not result.backup.exists()


def test_rename_failure_returns_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed rename is reported and leaves no backup behind."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old"})

    def _fail(self: Path, target: Path | str) -> Path:
        raise OSError("rename blocked")

    monkeypatch.setattr(Path, "rename", _fail)

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.backup is None
    assert len(result.errors) == 1
    assert "rename blocked" in result.errors[0]
    assert (target_root / "tvshow.nfo").read_text(encoding="utf-8") == "old"
    assert candidate.is_dir()


def test_promote_failure_rolls_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed promotion restores the target from the backup."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old"})
    real_rename = Path.rename

    def _fail_promote(self: Path, target: Path | str) -> Path:
        if self == candidate:
            raise OSError("promote blocked")
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", _fail_promote)

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.backup is None
    assert len(result.errors) == 1
    assert "promote blocked" in result.errors[0]
    assert (target_root / "tvshow.nfo").read_text(encoding="utf-8") == "old"
    assert candidate.is_dir()
    assert list(tmp_path.glob("target.backup-*")) == []


def test_promote_and_rollback_failure_reports_both(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When rollback fails too, both errors are reported and the backup kept."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old"})
    real_rename = Path.rename

    def _fail_promote(self: Path, target: Path | str) -> Path:
        if self != target_root:
            raise OSError("promote blocked")
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", _fail_promote)

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.backup is not None
    assert result.backup.is_dir()
    assert (result.backup / "tvshow.nfo").read_text(encoding="utf-8") == "old"
    assert len(result.errors) == 2
    assert "promote blocked" in result.errors[0]
    assert "Rollback failed" in result.errors[1]
    assert not target_root.exists()
    assert candidate.is_dir()


def test_missing_target_files_block_replace(tmp_path: Path) -> None:
    """A candidate that would drop target media is refused before any write."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(
        tmp_path / "target", {"tvshow.nfo": "old", "Season 01/old-s01e01.mkv": "video"}
    )

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.missing_files == [target_root / "Season 01" / "old-s01e01.mkv"]
    assert len(result.errors) == 1
    assert "missing 1 target file" in result.errors[0]
    assert "allow_partial_replacement" in result.errors[0]
    assert result.inherited == []
    assert result.backup is None
    assert (target_root / "Season 01" / "old-s01e01.mkv").exists()
    assert candidate.is_dir()


def test_allow_partial_replacement_proceeds(tmp_path: Path) -> None:
    """Explicit opt-in still swaps the target, keeping a backup."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(
        tmp_path / "target", {"tvshow.nfo": "old", "Season 01/old-s01e01.mkv": "video"}
    )

    result = replace_candidate(
        candidate, target_root, scope="series", allow_partial_replacement=True
    )

    assert result.errors == []
    assert not (target_root / "Season 01" / "old-s01e01.mkv").exists()
    assert result.backup is not None
    assert (result.backup / "Season 01" / "old-s01e01.mkv").exists()


def test_missing_files_block_dry_run_too(tmp_path: Path) -> None:
    """The safety check runs before planning inheritance, even on dry run."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(
        tmp_path / "target", {"tvshow.nfo": "old", "Season 01/old-s01e01.mkv": "video"}
    )

    result = replace_candidate(candidate, target_root, scope="series", dry_run=True)

    assert result.errors != []
    assert result.missing_files == [target_root / "Season 01" / "old-s01e01.mkv"]
    assert result.inherited == []


def test_promote_new_candidate(tmp_path: Path) -> None:
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    (candidate / "video.mkv").touch()
    destination = tmp_path / "library" / "Show"

    result = promote_candidate(candidate, destination)

    assert result.errors == []
    assert result.destination == destination
    assert not candidate.exists()
    assert (destination / "video.mkv").exists()


def test_promote_dry_run_does_not_move(tmp_path: Path) -> None:
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    destination = tmp_path / "library" / "Show"

    result = promote_candidate(candidate, destination, dry_run=True)

    assert result.errors == []
    assert candidate.exists()
    assert not destination.exists()


def test_promote_rejects_existing_destination(tmp_path: Path) -> None:
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    destination = tmp_path / "library" / "Show"
    destination.mkdir(parents=True)

    with pytest.raises(ValueError, match="Destination already exists"):
        promote_candidate(candidate, destination)
