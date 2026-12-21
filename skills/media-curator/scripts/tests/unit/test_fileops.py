"""Unit tests for FileOps class."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from media_curator.core.fileops import FileOps


class TestFileOpsEnsureDir:
    """Tests for ensure_dir method."""

    def test_creates_directory(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that directories are created."""
        new_dir = tmp_path / "test_dir"
        file_ops_real.ensure_dir(new_dir)
        assert new_dir.exists()
        assert new_dir.is_dir()

    def test_creates_nested_directories(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that nested directories are created."""
        nested_dir = tmp_path / "a" / "b" / "c"
        file_ops_real.ensure_dir(nested_dir)
        assert nested_dir.exists()
        assert nested_dir.is_dir()

    def test_dry_run_no_creation(self, tmp_path: Path, file_ops_dry: FileOps) -> None:
        """Test that dry-run doesn't create directories."""
        new_dir = tmp_path / "test_dir"
        file_ops_dry.ensure_dir(new_dir)
        assert not new_dir.exists()

    def test_idempotent(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that calling ensure_dir multiple times is safe."""
        new_dir = tmp_path / "test_dir"
        file_ops_real.ensure_dir(new_dir)
        file_ops_real.ensure_dir(new_dir)
        assert new_dir.exists()


class TestFileOpsMoveFile:
    """Tests for move_file method."""

    def test_moves_file(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that files are moved."""
        src = tmp_path / "source.txt"
        dst = tmp_path / "dest.txt"
        src.write_text("content")

        file_ops_real.move_file(src, dst)

        assert not src.exists()
        assert dst.exists()
        assert dst.read_text() == "content"

    def test_creates_parent_dir(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that parent directories are created."""
        src = tmp_path / "source.txt"
        dst = tmp_path / "subdir" / "dest.txt"
        src.write_text("content")

        file_ops_real.move_file(src, dst)

        assert dst.exists()
        assert dst.parent.exists()

    def test_dry_run_no_move(self, tmp_path: Path, file_ops_dry: FileOps) -> None:
        """Test that dry-run doesn't move files."""
        src = tmp_path / "source.txt"
        dst = tmp_path / "dest.txt"
        src.write_text("content")

        file_ops_dry.move_file(src, dst)

        assert src.exists()
        assert not dst.exists()

    def test_skip_if_dest_exists(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that existing destinations are not overwritten."""
        src = tmp_path / "source.txt"
        dst = tmp_path / "dest.txt"
        src.write_text("source content")
        dst.write_text("dest content")

        file_ops_real.move_file(src, dst)

        assert src.exists()
        assert dst.read_text() == "dest content"

    def test_skip_if_same_path(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that moving to same path is skipped."""
        src = tmp_path / "file.txt"
        src.write_text("content")

        file_ops_real.move_file(src, src)

        assert src.exists()


class TestFileOpsRenameFile:
    """Tests for rename_file method."""

    def test_renames_file(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that files are renamed."""
        src = tmp_path / "old_name.txt"
        dst = tmp_path / "new_name.txt"
        src.write_text("content")

        file_ops_real.rename_file(src, dst)

        assert not src.exists()
        assert dst.exists()
        assert dst.read_text() == "content"

    def test_dry_run_no_rename(self, tmp_path: Path, file_ops_dry: FileOps) -> None:
        """Test that dry-run doesn't rename files."""
        src = tmp_path / "old_name.txt"
        dst = tmp_path / "new_name.txt"
        src.write_text("content")

        file_ops_dry.rename_file(src, dst)

        assert src.exists()
        assert not dst.exists()


class TestFileOpsWriteTextIfAbsent:
    """Tests for write_text_if_absent method."""

    def test_writes_new_file(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that new files are written."""
        file = tmp_path / "new_file.txt"

        file_ops_real.write_text_if_absent(file, "content")

        assert file.exists()
        assert file.read_text() == "content"

    def test_skips_existing_file(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that existing files are not overwritten."""
        file = tmp_path / "existing.txt"
        file.write_text("original")

        file_ops_real.write_text_if_absent(file, "new content")

        assert file.read_text() == "original"

    def test_dry_run_no_write(self, tmp_path: Path, file_ops_dry: FileOps) -> None:
        """Test that dry-run doesn't write files."""
        file = tmp_path / "new_file.txt"

        file_ops_dry.write_text_if_absent(file, "content")

        assert not file.exists()


class TestFileOpsRemoveDirIfEmpty:
    """Tests for remove_dir_if_empty method."""

    def test_removes_empty_dir(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that empty directories are removed."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        file_ops_real.remove_dir_if_empty(empty_dir)

        assert not empty_dir.exists()

    def test_keeps_non_empty_dir(self, tmp_path: Path, file_ops_real: FileOps) -> None:
        """Test that non-empty directories are kept."""
        dir_with_file = tmp_path / "not_empty"
        dir_with_file.mkdir()
        (dir_with_file / "file.txt").touch()

        file_ops_real.remove_dir_if_empty(dir_with_file)

        assert dir_with_file.exists()

    def test_dry_run_no_remove(self, tmp_path: Path, file_ops_dry: FileOps) -> None:
        """Test that dry-run doesn't remove directories."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        file_ops_dry.remove_dir_if_empty(empty_dir)

        assert empty_dir.exists()


class TestFileOpsTransferModes:
    """Tests for source-preserving transfer modes."""

    def test_hardlink_preserves_source(self, tmp_path: Path) -> None:
        source = tmp_path / "source.mkv"
        destination = tmp_path / "library" / "source.mkv"
        source.write_bytes(b"media")

        FileOps(dry_run=False, transfer_mode="hardlink").move_file(source, destination)

        assert source.exists()
        assert destination.exists()
        assert source.samefile(destination)

    def test_copy_preserves_source(self, tmp_path: Path) -> None:
        source = tmp_path / "source.mkv"
        destination = tmp_path / "library" / "source.mkv"
        source.write_bytes(b"media")

        FileOps(dry_run=False, transfer_mode="copy").move_file(source, destination)

        assert source.exists()
        assert destination.read_bytes() == b"media"
        assert not source.samefile(destination)

    def test_hardlink_dry_run_does_not_create(self, tmp_path: Path) -> None:
        source = tmp_path / "source.mkv"
        destination = tmp_path / "library" / "source.mkv"
        source.write_bytes(b"media")

        FileOps(dry_run=True, transfer_mode="hardlink").move_file(source, destination)

        assert source.exists()
        assert not destination.exists()


class TestFileOpsCopySpaceCheck:
    """Copy transfers refuse to start when the destination has too little free space."""

    def test_copy_raises_when_free_space_below_file_size(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = tmp_path / "source.mkv"
        destination = tmp_path / "library" / "source.mkv"
        source.write_bytes(b"x" * 50)
        monkeypatch.setattr(
            "media_curator.core.fileops.shutil.disk_usage",
            lambda _path: SimpleNamespace(total=100, used=95, free=5),
        )

        ops = FileOps(dry_run=False, transfer_mode="copy")
        with pytest.raises(OSError, match="disk space"):
            ops.move_file(source, destination)

        assert source.exists()
        assert not destination.exists()

    def test_copy_succeeds_when_space_is_enough(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = tmp_path / "source.mkv"
        destination = tmp_path / "library" / "source.mkv"
        source.write_bytes(b"x" * 50)
        monkeypatch.setattr(
            "media_curator.core.fileops.shutil.disk_usage",
            lambda _path: SimpleNamespace(total=1000, used=0, free=1000),
        )

        FileOps(dry_run=False, transfer_mode="copy").move_file(source, destination)

        assert destination.read_bytes() == b"x" * 50

    def test_move_mode_does_not_check_free_space(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = tmp_path / "source.mkv"
        destination = tmp_path / "library" / "source.mkv"
        source.write_bytes(b"x" * 50)
        monkeypatch.setattr(
            "media_curator.core.fileops.shutil.disk_usage",
            lambda _path: SimpleNamespace(total=100, used=100, free=0),
        )

        FileOps(dry_run=False, transfer_mode="move").move_file(source, destination)

        assert destination.exists()
        assert not source.exists()
