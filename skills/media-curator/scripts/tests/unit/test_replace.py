"""Unit tests for candidate replacement."""

from pathlib import Path

import pytest

from media_curator.features import replace as replace_module
from media_curator.features.replace import (
    MERGE_NOTE,
    _blocking_missing,
    ensure_same_device,
    inspect_deploy_state,
    merge_candidate,
    promote_candidate,
    replace_candidate,
)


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


def test_inherit_failure_aborts_before_backup_or_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed inheritance copy leaves target untouched and performs no renames."""
    candidate = _make_show(tmp_path / "candidate", {"Season 01/new.mkv": "new"})
    target_root = _make_show(tmp_path / "target", {"poster.jpg": "art"})

    def _fail_copy(src: object, dst: object) -> None:
        raise OSError("unreadable inherit source")

    monkeypatch.setattr(replace_module.shutil, "copy2", _fail_copy)

    result = replace_candidate(candidate, target_root, scope="series")

    assert result.backup is None
    assert any("Inherit failed" in error for error in result.errors)
    assert list(tmp_path.glob("target.backup-*")) == []
    assert (target_root / "poster.jpg").read_text(encoding="utf-8") == "art"
    assert candidate.is_dir()
    assert (candidate / "Season 01" / "new.mkv").exists()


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

    result = replace_candidate(candidate, target_root, scope="season", season=2, delete=True)

    assert result.errors == []
    assert result.destination == target_root / "Season 02"
    assert (target_root / "Season 02" / "new.mkv").exists()
    assert not (target_root / "Season 02" / "old.mkv").exists()
    assert (target_root / "Season 01" / "keep.mkv").exists()
    backup = result.backup
    assert backup is not None
    assert backup.name.startswith("Season 02.backup-")
    assert (backup / "old.mkv").read_text(encoding="utf-8") == "old"


def test_season_scope_never_touches_show_root(tmp_path: Path) -> None:
    """Season scope skips show-level inheritance and leaves the show root untouched."""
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

    result = replace_candidate(candidate, target_root, scope="season", season=2, delete=True)

    assert result.errors == []
    assert result.inherited == []
    assert (target_root / "tvshow.nfo").read_text(encoding="utf-8") == "<tvshow/>"
    assert (target_root / "poster.jpg").read_text(encoding="utf-8") == "poster"
    assert [p.name for p in target_root.glob("*.nfo")] == ["tvshow.nfo"]
    assert len(list(target_root.glob("Season 02.backup-*"))) == 1
    assert not (candidate / "tvshow.nfo").exists()
    assert not (candidate / "poster.jpg").exists()


def test_season_scope_inherits_season_level_metadata(tmp_path: Path) -> None:
    """Missing NFOs and artwork inside the swapped season are copied from the target."""
    candidate = _make_show(tmp_path / "candidate", {"Season 02/new.mkv": "new"})
    target_root = _make_show(
        tmp_path / "target",
        {
            "Season 02/old-s02e01.nfo": "<episode/>",
            "Season 02/poster.jpg": "art",
        },
    )

    result = replace_candidate(candidate, target_root, scope="season", season=2)

    assert result.errors == []
    assert len(result.inherited) == 2
    assert (target_root / "Season 02" / "old-s02e01.nfo").read_text(
        encoding="utf-8"
    ) == "<episode/>"
    assert (target_root / "Season 02" / "poster.jpg").exists()
    assert (target_root / "Season 02" / "new.mkv").exists()
    assert result.backup is not None
    assert (result.backup / "old-s02e01.nfo").exists()


def test_season_pure_add_no_backup_zero_padded_destination(tmp_path: Path) -> None:
    """Missing destination season is a pure add into a zero-padded Season folder."""
    candidate = _make_show(
        tmp_path / "candidate",
        {"Season 2/new.mkv": "new", "Season 01/other.mkv": "other"},
    )
    target_root = _make_show(tmp_path / "target", {"Season 01/keep.mkv": "keep"})

    result = replace_candidate(candidate, target_root, scope="season", season=2)

    assert result.errors == []
    assert result.backup is None
    assert result.destination == target_root / "Season 02"
    assert (target_root / "Season 02" / "new.mkv").read_text(encoding="utf-8") == "new"
    assert not (candidate / "Season 2").exists()
    assert (candidate / "Season 01" / "other.mkv").exists()
    assert (target_root / "Season 01" / "keep.mkv").exists()
    assert list(target_root.glob("*.backup-*")) == []
    assert list(tmp_path.glob("*.backup-*")) == []


def test_season_existing_empty_destination_backs_up(tmp_path: Path) -> None:
    """An existing empty destination season takes the backup + swap branch."""
    candidate = _make_show(tmp_path / "candidate", {"Season 02/new.mkv": "new"})
    target_root = _make_show(tmp_path / "target", {"Season 01/keep.mkv": "keep"})
    (target_root / "Season 02").mkdir()

    result = replace_candidate(candidate, target_root, scope="season", season=2)

    assert result.errors == []
    assert result.notes == []
    backup = result.backup
    assert backup is not None
    assert backup.name.startswith("Season 02.backup-")
    assert backup.is_dir()
    assert list(backup.iterdir()) == []
    assert (target_root / "Season 02" / "new.mkv").exists()


def test_season_pure_add_dry_run_reports_no_backup_and_other_seasons(tmp_path: Path) -> None:
    """Dry-run pure add reports backup=None, a note and untouched other seasons."""
    candidate = _make_show(
        tmp_path / "candidate",
        {"Season 02/new.mkv": "new", "Season 01/other.mkv": "other"},
    )
    target_root = _make_show(tmp_path / "target", {"Season 01/keep.mkv": "keep"})

    result = replace_candidate(candidate, target_root, scope="season", season=2, dry_run=True)

    assert result.errors == []
    assert result.backup is None
    assert result.destination == target_root / "Season 02"
    assert any("pure add, no backup" in note for note in result.notes)
    assert result.stays_in_place == [candidate / "Season 01"]
    assert any("stays in place" in note for note in result.notes)
    assert not result.destination.exists()
    assert (candidate / "Season 02" / "new.mkv").exists()
    assert (candidate / "Season 01" / "other.mkv").exists()
    assert (target_root / "Season 01" / "keep.mkv").exists()
    assert list(tmp_path.glob("*.backup-*")) == []


def test_blocking_missing_against_missing_destination_is_empty(tmp_path: Path) -> None:
    """A destination that does not exist has no target files to block on."""
    source = _make_show(tmp_path / "candidate", {"Season 02/new.mkv": "new"})
    assert _blocking_missing(source, tmp_path / "target" / "Season 02") == []
    assert _blocking_missing(source, tmp_path / "absent") == []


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
    assert "--delete" in result.errors[0]
    assert (
        "--delete deletes nothing; target-unique files are moved into the backup"
        in (result.errors[0])
    )
    assert result.inherited == []
    assert result.backup is None
    assert (target_root / "Season 01" / "old-s01e01.mkv").exists()
    assert candidate.is_dir()


def test_delete_proceeds_without_deleting_target_unique_files(tmp_path: Path) -> None:
    """--delete permits the swap; target-unique files land in the backup, never deleted."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(
        tmp_path / "target", {"tvshow.nfo": "old", "Season 01/old-s01e01.mkv": "video"}
    )

    result = replace_candidate(candidate, target_root, scope="series", delete=True)

    assert result.errors == []
    assert not (target_root / "Season 01" / "old-s01e01.mkv").exists()
    assert result.backup is not None
    assert (result.backup / "Season 01" / "old-s01e01.mkv").read_text(encoding="utf-8") == "video"


def test_delete_has_no_old_name_alias(tmp_path: Path) -> None:
    """The old allow_partial_replacement keyword is gone, not aliased."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old"})

    with pytest.raises(TypeError):
        replace_candidate(
            candidate, target_root, scope="series", **{"allow_partial_replacement": True}
        )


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


def test_ensure_same_device_allows_same_device(tmp_path: Path) -> None:
    """Paths on one device pass, including a destination that does not exist yet."""
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    ensure_same_device(candidate, tmp_path / "library" / "Show")


def test_ensure_same_device_refuses_different_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Different devices with different drive/root anchors are refused."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    candidate.mkdir()
    destination.mkdir()
    monkeypatch.setattr(replace_module, "_stat_device", lambda p: 1 if p == candidate else 2)
    monkeypatch.setattr(replace_module, "_anchor", lambda p: "C:/" if p == candidate else "D:/")

    with pytest.raises(ValueError, match="Cross-device deploy refused"):
        ensure_same_device(candidate, destination)


def test_ensure_same_device_refuses_ambiguous(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Different devices on the same anchor are ambiguous and refused."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    candidate.mkdir()
    destination.mkdir()
    monkeypatch.setattr(replace_module, "_stat_device", lambda p: 1 if p == candidate else 2)
    monkeypatch.setattr(replace_module, "_anchor", lambda _p: "C:/")

    with pytest.raises(ValueError, match="Ambiguous device check refused"):
        ensure_same_device(candidate, destination)


def test_replace_refuses_cross_device_before_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A device-check refusal happens before inheritance or any rename."""
    candidate = _make_show(tmp_path / "candidate", {"tvshow.nfo": "new"})
    target_root = _make_show(tmp_path / "target", {"tvshow.nfo": "old", "poster.jpg": "art"})

    def _refuse(_candidate: Path, _destination: Path) -> None:
        raise ValueError("cross device")

    monkeypatch.setattr(replace_module, "ensure_same_device", _refuse)

    with pytest.raises(ValueError, match="cross device"):
        replace_candidate(candidate, target_root, scope="series")

    assert (target_root / "tvshow.nfo").read_text(encoding="utf-8") == "old"
    assert (candidate / "tvshow.nfo").read_text(encoding="utf-8") == "new"
    assert not (candidate / "poster.jpg").exists()
    assert list(tmp_path.glob("*.backup-*")) == []


def test_promote_refuses_cross_device_before_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Promote runs the same device check before making parent dirs or renaming."""
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    destination = tmp_path / "library" / "Show"

    def _refuse(_candidate: Path, _destination: Path) -> None:
        raise ValueError("cross device")

    monkeypatch.setattr(replace_module, "ensure_same_device", _refuse)

    with pytest.raises(ValueError, match="cross device"):
        promote_candidate(candidate, destination)

    assert candidate.is_dir()
    assert not destination.exists()
    assert not destination.parent.exists()


def test_inspect_deploy_state_intact(tmp_path: Path) -> None:
    """Candidate and destination both present means intact."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    candidate.mkdir()
    destination.mkdir()

    evidence = inspect_deploy_state(candidate, destination, job_data={})

    assert evidence["state"] == "intact"
    assert evidence["candidate_exists"] is True
    assert evidence["destination_exists"] is True
    assert evidence["backup_exists"] is False
    assert evidence["backups"] == []


def test_inspect_deploy_state_backed_up(tmp_path: Path) -> None:
    """Candidate present, destination missing and a backup present means backed_up."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "library" / "Show"
    destination.parent.mkdir(parents=True)
    candidate.mkdir()
    backup = destination.with_name("Show.backup-20261221-000000")
    backup.mkdir()

    evidence = inspect_deploy_state(candidate, destination, job_data={})

    assert evidence["state"] == "backed_up"
    assert evidence["backups"] == [str(backup)]


def test_inspect_deploy_state_promoted(tmp_path: Path) -> None:
    """Destination present, candidate missing and a backup present means promoted."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    destination.mkdir()
    backup = destination.with_name("destination.backup-20261221-000000")
    backup.mkdir()

    evidence = inspect_deploy_state(candidate, destination, job_data={})

    assert evidence["state"] == "promoted"
    assert evidence["candidate_exists"] is False
    assert evidence["destination_exists"] is True
    assert evidence["backup_exists"] is True


def test_inspect_deploy_state_promoted_pure_add(tmp_path: Path) -> None:
    """Pure-add promotion is confirmed only by destination-referencing job history."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "target" / "Season 02"
    destination.mkdir(parents=True)
    job_data = {
        "history": [
            {
                "task": "deploy_replace_pure_add",
                "detail": f"promoted into {destination}",
                "outcome": "ok",
                "ts": "2026-12-21T00:00:00+00:00",
            }
        ]
    }

    evidence = inspect_deploy_state(candidate, destination, job_data=job_data)

    assert evidence["state"] == "promoted_pure_add"
    assert evidence["pure_add_history"] is True
    assert evidence["backup_exists"] is False
    assert evidence["backups"] == []


def test_inspect_deploy_state_destination_without_history_is_ambiguous(tmp_path: Path) -> None:
    """Destination present, candidate missing, no backup and no matching history is ambiguous."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    destination.mkdir()

    assert inspect_deploy_state(candidate, destination, job_data={})["state"] == "ambiguous"

    wrong_task = {
        "history": [
            {
                "task": "deploy_other",
                "detail": f"promoted into {destination}",
                "outcome": "ok",
                "ts": "2026-12-21T00:00:00+00:00",
            }
        ]
    }
    assert inspect_deploy_state(candidate, destination, job_data=wrong_task)["state"] == "ambiguous"

    other_destination = {
        "history": [
            {
                "task": "deploy_replace_pure_add",
                "detail": f"promoted into {tmp_path / 'elsewhere'}",
                "outcome": "ok",
                "ts": "2026-12-21T00:00:00+00:00",
            }
        ]
    }
    assert (
        inspect_deploy_state(candidate, destination, job_data=other_destination)["state"]
        == "ambiguous"
    )


def test_inspect_deploy_state_promoted_unrecorded_when_gates_pass(tmp_path: Path) -> None:
    """Destination present, candidate gone, no history but verify passed is unrecorded."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    destination.mkdir()
    job_data = {"stage": "verify", "verify_status": "passed"}

    evidence = inspect_deploy_state(candidate, destination, job_data=job_data)

    assert evidence["state"] == "promoted_unrecorded"


def test_inspect_deploy_state_without_verify_stays_ambiguous(tmp_path: Path) -> None:
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    destination.mkdir()
    job_data = {"stage": "verify", "verify_status": None}

    assert inspect_deploy_state(candidate, destination, job_data=job_data)["state"] == "ambiguous"


def test_inspect_deploy_state_field_pure_add_with_mixed_path_form(
    tmp_path: Path,
) -> None:
    """Field state: history entry present, candidate moved away, target present, no backup."""
    candidate = tmp_path / "candidate" / "Season 02"
    destination = tmp_path / "library" / "Show" / "Season 02"
    destination.mkdir(parents=True)
    history_path = str(destination).replace("\\", "/")
    job_data = {
        "history": [
            {
                "task": "deploy_replace_pure_add",
                "detail": f"promoted into {history_path}",
                "outcome": "ok",
                "ts": "2026-12-21T00:00:00+00:00",
            }
        ]
    }

    evidence = inspect_deploy_state(candidate, destination, job_data=job_data)

    assert evidence["state"] == "promoted_pure_add"
    assert evidence["candidate_exists"] is False
    assert evidence["backup_exists"] is False


def test_inspect_deploy_state_pure_add_with_leftover_candidate_show_dir(
    tmp_path: Path,
) -> None:
    """Season pure add leaves the candidate show root behind; still recognized."""
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    destination = tmp_path / "library" / "Show"
    destination.mkdir(parents=True)
    job_data = {
        "history": [
            {
                "task": "deploy_replace_pure_add",
                "detail": f"promoted into {destination / 'Season 02'}",
                "outcome": "ok",
                "ts": "2026-12-21T00:00:00+00:00",
            }
        ]
    }

    evidence = inspect_deploy_state(candidate, destination, job_data=job_data)

    assert evidence["state"] == "promoted_pure_add"


def test_merge_moves_missing_files_into_existing_season(tmp_path: Path) -> None:
    candidate = _make_show(tmp_path / "candidate", {"Season 01/Show - 02.mkv": "episode two"})
    target = _make_show(tmp_path / "target", {"Season 01/Show - 01.mkv": "episode one"})

    result = merge_candidate(candidate, target, 1)

    assert result.errors == []
    assert result.destination == target / "Season 01"
    assert len(result.moves) == 1
    assert (target / "Season 01" / "Show - 02.mkv").read_text(encoding="utf-8") == "episode two"
    assert not (candidate / "Season 01" / "Show - 02.mkv").exists()
    assert (target / "Season 01" / "Show - 01.mkv").read_text(encoding="utf-8") == "episode one"
    assert list(target.parent.glob("*.backup-*")) == []
    assert MERGE_NOTE in result.notes


def test_merge_same_size_skips_and_rerun_moves_nothing(tmp_path: Path) -> None:
    candidate = _make_show(
        tmp_path / "candidate",
        {"Season 01/Show - 01.mkv": "same-size-new", "Season 01/Show - 02.mkv": "episode two"},
    )
    target = _make_show(tmp_path / "target", {"Season 01/Show - 01.mkv": "same-size-old"})

    first = merge_candidate(candidate, target, 1)

    assert first.errors == []
    assert first.skipped == [target / "Season 01" / "Show - 01.mkv"]
    assert (target / "Season 01" / "Show - 01.mkv").read_text(encoding="utf-8") == "same-size-old"
    assert (target / "Season 01" / "Show - 02.mkv").is_file()

    second = merge_candidate(candidate, target, 1)

    assert second.errors == []
    assert second.moves == []
    assert second.skipped == [target / "Season 01" / "Show - 01.mkv"]
    assert (target / "Season 01" / "Show - 01.mkv").read_text(encoding="utf-8") == "same-size-old"


def test_merge_collision_aborts_with_zero_writes(tmp_path: Path) -> None:
    candidate = _make_show(
        tmp_path / "candidate",
        {"Season 01/Show - 01.mkv": "new-longer-content", "Season 01/Show - 02.mkv": "new two"},
    )
    target = _make_show(tmp_path / "target", {"Season 01/Show - 01.mkv": "old"})

    result = merge_candidate(candidate, target, 1)

    assert result.collisions == [target / "Season 01" / "Show - 01.mkv"]
    assert result.errors
    assert "collision" in result.errors[0].lower()
    assert not (target / "Season 01" / "Show - 02.mkv").exists()
    assert (candidate / "Season 01" / "Show - 02.mkv").is_file()
    assert (candidate / "Season 01" / "Show - 01.mkv").is_file()
    assert (target / "Season 01" / "Show - 01.mkv").read_text(encoding="utf-8") == "old"


def test_merge_refuses_missing_destination_season_with_replace_hint(tmp_path: Path) -> None:
    candidate = _make_show(tmp_path / "candidate", {"Season 02/Show - 01.mkv": "episode"})
    target = _make_show(tmp_path / "target", {"Season 01/Show - 01.mkv": "existing"})

    with pytest.raises(ValueError, match="deploy replace"):
        merge_candidate(candidate, target, 2)

    assert not (target / "Season 02").exists()
    assert (candidate / "Season 02" / "Show - 01.mkv").is_file()


def test_merge_refuses_missing_candidate_season(tmp_path: Path) -> None:
    candidate = _make_show(tmp_path / "candidate", {"Season 01/Show - 01.mkv": "episode"})
    target = _make_show(tmp_path / "target", {"Season 01/Show - 01.mkv": "existing"})

    with pytest.raises(ValueError, match="Candidate season directory missing"):
        merge_candidate(candidate, target, 2)


def test_merge_dry_run_reports_plan_and_moves_nothing(tmp_path: Path) -> None:
    candidate = _make_show(tmp_path / "candidate", {"Season 01/Show - 02.mkv": "episode two"})
    target = _make_show(tmp_path / "target", {"Season 01/Show - 01.mkv": "episode one"})

    result = merge_candidate(candidate, target, 1, dry_run=True)

    assert result.errors == []
    assert len(result.moves) == 1
    assert result.skipped == []
    assert result.collisions == []
    assert MERGE_NOTE in result.notes
    assert (candidate / "Season 01" / "Show - 02.mkv").is_file()
    assert not (target / "Season 01" / "Show - 02.mkv").exists()


def test_merge_refuses_cross_device_before_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = _make_show(tmp_path / "candidate", {"Season 01/Show - 02.mkv": "episode two"})
    target = _make_show(tmp_path / "target", {"Season 01/Show - 01.mkv": "episode one"})

    def _refuse(_candidate: Path, _destination: Path) -> None:
        raise ValueError("cross device")

    monkeypatch.setattr(replace_module, "ensure_same_device", _refuse)

    with pytest.raises(ValueError, match="cross device"):
        merge_candidate(candidate, target, 1)

    assert (candidate / "Season 01" / "Show - 02.mkv").is_file()
    assert not (target / "Season 01" / "Show - 02.mkv").exists()
