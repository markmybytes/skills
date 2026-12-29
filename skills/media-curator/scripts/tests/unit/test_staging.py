"""Unit tests for qBittorrent-to-staging copy."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from media_curator import job
from media_curator.features.staging import (
    PART_SUFFIX,
    StageResult,
    is_part_file,
    part_file_block_error,
    stage_copy,
)


def _make_job(tmp_path: Path, *, staging_root: str = "/bound/staging") -> Path:
    path = tmp_path / "job.json"
    job.save(
        path,
        {
            "job_id": "frieren-s01",
            "stage": "download",
            "runtime_root": "/m",
            "staging_root": staging_root,
            "library_root": "/l",
            "notion_page_id": "page-1",
            "qbit_hash": "abc123",
        },
    )
    return path


def _symlink(target: Path, link: Path) -> None:
    """Create a symlink or skip the test where the OS forbids it."""
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError, NotImplementedError:
        pytest.skip("symlink creation not supported on this platform")


class TestFileSource:
    """Tests for staging a single file."""

    def test_copies_into_staging_root(self, tmp_path: Path) -> None:
        src = tmp_path / "download" / "Episode.01.mkv"
        src.parent.mkdir()
        src.write_bytes(b"episode-bytes")
        staging = tmp_path / "staging"

        result = stage_copy(src, staging)

        assert result.placed == [(src, staging / "Episode.01.mkv")]
        assert result.skipped == []
        assert result.errors == []
        assert (staging / "Episode.01.mkv").read_bytes() == b"episode-bytes"

    def test_source_is_retained(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"seed-me")
        staging = tmp_path / "staging"

        stage_copy(src, staging)

        assert src.read_bytes() == b"seed-me"

    def test_missing_source_reports_error(self, tmp_path: Path) -> None:
        result = stage_copy(tmp_path / "absent.mkv", tmp_path / "staging")

        assert result.placed == []
        assert len(result.errors) == 1
        assert not (tmp_path / "staging").exists()


class TestDirectorySource:
    """Tests for staging a directory tree."""

    def test_copies_contents_and_preserves_relative_paths(self, tmp_path: Path) -> None:
        src = tmp_path / "[Group] Show S01" / "Season 1"
        src.mkdir(parents=True)
        (src / "Show.S01E01.mkv").write_bytes(b"one")
        (src / "Show.S01E02.mkv").write_bytes(b"two")
        (src / "Subs").mkdir()
        (src / "Subs" / "Show.S01E01.ass").write_bytes(b"sub")
        staging = tmp_path / "staging"

        result = stage_copy(tmp_path / "[Group] Show S01", staging)

        assert (staging / "Season 1" / "Show.S01E01.mkv").read_bytes() == b"one"
        assert (staging / "Season 1" / "Subs" / "Show.S01E01.ass").read_bytes() == b"sub"
        assert [dst for _, dst in result.placed] == [
            staging / "Season 1" / "Show.S01E01.mkv",
            staging / "Season 1" / "Show.S01E02.mkv",
            staging / "Season 1" / "Subs" / "Show.S01E01.ass",
        ]
        assert (tmp_path / "[Group] Show S01" / "Season 1" / "Show.S01E01.mkv").exists()


class TestExistingDestination:
    """Tests that staging never overwrites."""

    def test_existing_file_is_skipped(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"new")
        staging = tmp_path / "staging"
        staging.mkdir()
        existing = staging / "Episode.01.mkv"
        existing.write_bytes(b"old")

        result = stage_copy(src, staging)

        assert result.placed == []
        assert result.skipped == [(src, existing)]
        assert existing.read_bytes() == b"old"

    def test_existing_nested_file_is_skipped(self, tmp_path: Path) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "a.mkv").write_bytes(b"new")
        (src / "keep.mkv").write_bytes(b"new")
        staging = tmp_path / "staging"
        (staging).mkdir()
        (staging / "a.mkv").write_bytes(b"old")

        result = stage_copy(src, staging)

        assert result.skipped == [(src / "a.mkv", staging / "a.mkv")]
        assert result.placed == [(src / "keep.mkv", staging / "keep.mkv")]
        assert (staging / "a.mkv").read_bytes() == b"old"


class TestDryRun:
    """Tests for dry-run mode."""

    def test_dry_run_writes_nothing(self, tmp_path: Path) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "a.mkv").write_bytes(b"data")
        staging = tmp_path / "staging"

        result = stage_copy(src, staging, dry_run=True)

        assert [dst for _, dst in result.placed] == [staging / "a.mkv"]
        assert result.errors == []
        assert not staging.exists()

    def test_dry_run_does_not_touch_job(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"data")
        job_path = _make_job(tmp_path)

        stage_copy(src, tmp_path / "staging", dry_run=True, job_path=job_path)

        loaded = job.load(job_path)
        assert loaded["stage"] == "download"
        assert "source_path" not in loaded


class TestJobUpdate:
    """Tests for job state after a real stage."""

    def test_successful_stage_records_stage_details(self, tmp_path: Path) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "a.mkv").write_bytes(b"data")
        staging = tmp_path / "staging"
        job_path = _make_job(tmp_path)
        before = job.load(job_path)["updated_at"]

        result = stage_copy(src, staging, job_path=job_path)

        assert result.errors == []
        loaded = job.load(job_path)
        assert loaded["stage"] == "stage"
        assert loaded["source_path"] == str(src)
        assert loaded["staging_root"] == "/bound/staging"
        assert loaded["updated_at"] != before

    def test_failed_stage_leaves_job_alone(self, tmp_path: Path) -> None:
        job_path = _make_job(tmp_path)

        stage_copy(tmp_path / "absent", tmp_path / "staging", job_path=job_path)

        assert job.load(job_path)["stage"] == "download"


class TestStageResult:
    """Tests for the result container."""

    def test_lists_start_empty_and_independent(self) -> None:
        first = StageResult()
        second = StageResult()
        first.errors.append("boom")

        assert first.placed == [] and first.skipped == []
        assert second.errors == []


class TestSymlinks:
    """Symlinks are never followed, at the source or inside a directory."""

    def test_symlink_file_source_rejected(self, tmp_path: Path) -> None:
        real = tmp_path / "real.mkv"
        real.write_bytes(b"data")
        link = tmp_path / "link.mkv"
        _symlink(real, link)
        staging = tmp_path / "staging"

        result = stage_copy(link, staging)

        assert result.placed == []
        assert len(result.errors) == 1
        assert "Symlink source not staged" in result.errors[0]
        assert not staging.exists()

    def test_symlink_directory_source_rejected(self, tmp_path: Path) -> None:
        real_dir = tmp_path / "release"
        real_dir.mkdir()
        (real_dir / "a.mkv").write_bytes(b"data")
        link = tmp_path / "link"
        _symlink(real_dir, link)
        staging = tmp_path / "staging"

        result = stage_copy(link, staging)

        assert result.placed == []
        assert "Symlink source not staged" in result.errors[0]
        assert not staging.exists()

    def test_symlink_file_in_directory_reported(self, tmp_path: Path) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "real.mkv").write_bytes(b"real")
        outside = tmp_path / "outside.mkv"
        outside.write_bytes(b"secret")
        _symlink(outside, src / "link.mkv")
        staging = tmp_path / "staging"

        result = stage_copy(src, staging)

        assert result.placed == [(src / "real.mkv", staging / "real.mkv")]
        assert len(result.errors) == 1
        assert "link.mkv" in result.errors[0]
        assert not (staging / "link.mkv").exists()
        assert outside.read_bytes() == b"secret"

    def test_symlink_directory_in_directory_not_followed(self, tmp_path: Path) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "real.mkv").write_bytes(b"real")
        external = tmp_path / "external"
        external.mkdir()
        (external / "secret.mkv").write_bytes(b"secret")
        _symlink(external, src / "linked")
        staging = tmp_path / "staging"

        result = stage_copy(src, staging)

        assert result.placed == [(src / "real.mkv", staging / "real.mkv")]
        assert len(result.errors) == 1
        assert "linked" in result.errors[0]
        assert not (staging / "linked").exists()
        assert not (staging / "secret.mkv").exists()

    def test_symlink_error_blocks_job_update(self, tmp_path: Path) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "real.mkv").write_bytes(b"real")
        outside = tmp_path / "outside.mkv"
        outside.write_bytes(b"secret")
        _symlink(outside, src / "link.mkv")
        job_path = _make_job(tmp_path)

        stage_copy(src, tmp_path / "staging", job_path=job_path)

        assert job.load(job_path)["stage"] == "download"


class TestSymlinkBranchesWithoutOsSupport:
    """Branch coverage for symlink rejection where the OS cannot create symlinks."""

    def test_symlink_source_branch(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "a.mkv").write_bytes(b"data")
        monkeypatch.setattr(Path, "is_symlink", lambda self: self == src)

        result = stage_copy(src, tmp_path / "staging")

        assert result.placed == []
        assert "Symlink source not staged" in result.errors[0]
        assert not (tmp_path / "staging").exists()

    def test_symlink_entry_branch(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "real.mkv").write_bytes(b"real")
        (src / "link.mkv").write_bytes(b"linked")
        monkeypatch.setattr(Path, "is_symlink", lambda self: self == src / "link.mkv")

        result = stage_copy(src, tmp_path / "staging")

        assert result.placed == [(src / "real.mkv", tmp_path / "staging" / "real.mkv")]
        assert len(result.errors) == 1
        assert "link.mkv" in result.errors[0]


class TestAtomicPartFiles:
    """Staging writes through a .part file and renames atomically."""

    def test_part_suffix_and_detection(self) -> None:
        assert PART_SUFFIX == ".part"
        assert is_part_file(Path("/x/Episode.mkv.part"))
        assert not is_part_file(Path("/x/Episode.mkv"))

    def test_part_block_error_names_file_and_remediation(self) -> None:
        message = part_file_block_error(Path("nested/Show - 02.mkv.part"))

        assert "nested/Show - 02.mkv.part" in message
        assert "interrupted staging transfer" in message
        assert "delete" in message and "rename" in message

    def test_copy_leaves_no_part_file(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"episode-bytes")
        staging = tmp_path / "staging"

        result = stage_copy(src, staging)

        assert result.errors == []
        assert (staging / "Episode.01.mkv").read_bytes() == b"episode-bytes"
        assert not (staging / "Episode.01.mkv.part").exists()

    def test_existing_same_size_is_skipped_not_error(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"new")
        staging = tmp_path / "staging"
        staging.mkdir()
        existing = staging / "Episode.01.mkv"
        existing.write_bytes(b"old")

        result = stage_copy(src, staging)

        assert result.skipped == [(src, existing)]
        assert result.errors == []
        assert existing.read_bytes() == b"old"

    def test_existing_different_size_is_error_without_overwrite(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"new-content")
        staging = tmp_path / "staging"
        staging.mkdir()
        existing = staging / "Episode.01.mkv"
        existing.write_bytes(b"old")

        result = stage_copy(src, staging)

        assert result.placed == []
        assert result.skipped == []
        assert len(result.errors) == 1
        assert "different size" in result.errors[0]
        assert existing.read_bytes() == b"old"

    def test_leftover_part_is_deleted_and_recopied(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"fresh-bytes")
        staging = tmp_path / "staging"
        staging.mkdir()
        leftover = staging / "Episode.01.mkv.part"
        leftover.write_bytes(b"stale")

        result = stage_copy(src, staging)

        assert result.errors == []
        assert result.placed == [(src, staging / "Episode.01.mkv")]
        assert (staging / "Episode.01.mkv").read_bytes() == b"fresh-bytes"
        assert not leftover.exists()

    def test_dry_run_leaves_leftover_part_untouched(self, tmp_path: Path) -> None:
        src = tmp_path / "Episode.01.mkv"
        src.write_bytes(b"fresh-bytes")
        staging = tmp_path / "staging"
        staging.mkdir()
        leftover = staging / "Episode.01.mkv.part"
        leftover.write_bytes(b"stale")

        result = stage_copy(src, staging, dry_run=True)

        assert result.placed == [(src, staging / "Episode.01.mkv")]
        assert leftover.read_bytes() == b"stale"
        assert not (staging / "Episode.01.mkv").exists()


class TestPreflight:
    """Pre-flight disk space and Unicode case-fold collision checks."""

    def test_insufficient_disk_space_is_error_and_copies_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "a.mkv").write_bytes(b"x" * 100)
        staging = tmp_path / "staging"
        monkeypatch.setattr(
            "media_curator.features.staging.shutil.disk_usage",
            lambda _path: SimpleNamespace(total=1000, used=995, free=5),
        )

        result = stage_copy(src, staging)

        assert result.placed == []
        assert len(result.errors) == 1
        assert "disk space" in result.errors[0].lower()
        assert not staging.exists()

    def test_enough_disk_space_allows_copy(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        src = tmp_path / "a.mkv"
        src.write_bytes(b"data")
        staging = tmp_path / "staging"
        monkeypatch.setattr(
            "media_curator.features.staging.shutil.disk_usage",
            lambda _path: SimpleNamespace(total=1000, used=0, free=1000),
        )

        result = stage_copy(src, staging)

        assert result.errors == []
        assert (staging / "a.mkv").read_bytes() == b"data"

    def test_planned_unicode_casefold_collision_is_error(self, tmp_path: Path) -> None:
        src = tmp_path / "release"
        src.mkdir()
        (src / "straße.mkv").write_bytes(b"one")
        (src / "strasse.mkv").write_bytes(b"two")
        staging = tmp_path / "staging"

        result = stage_copy(src, staging)

        assert result.placed == []
        assert any("case-fold" in error for error in result.errors)
        assert not staging.exists()

    def test_planned_collision_with_existing_file_is_error(self, tmp_path: Path) -> None:
        src = tmp_path / "show.mkv"
        src.write_bytes(b"new")
        staging = tmp_path / "staging"
        staging.mkdir()
        existing = staging / "SHOW.mkv"
        existing.write_bytes(b"existing")

        result = stage_copy(src, staging)

        assert result.placed == []
        assert any("case-fold" in error for error in result.errors)
        assert existing.read_bytes() == b"existing"
