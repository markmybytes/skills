"""Unit tests for job state helpers."""

import json
from pathlib import Path
from typing import Any

import pytest

from media_curator import job


def _state(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "job_id": "frieren-s01",
        "stage": "download",
        "runtime_root": "/media/anime",
        "staging_root": "/media/staging",
        "library_root": "/media/library",
        "notion_page_id": "page-1",
        "qbit_hash": "abc123",
    }
    data.update(overrides)
    return data


class TestSaveAndLoad:
    """Tests for save/load round trip."""

    def test_round_trip_preserves_fields(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(qbit_name="hello zip"))

        loaded = job.load(path)

        assert loaded["job_id"] == "frieren-s01"
        assert loaded["qbit_name"] == "hello zip"

    def test_timestamps_added_when_missing(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        loaded = job.load(path)

        assert loaded["created_at"].endswith("+00:00")
        assert loaded["updated_at"] == loaded["created_at"]

    def test_existing_timestamps_kept(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(created_at="2020-01-01T00:00:00+00:00"))

        loaded = job.load(path)

        assert loaded["created_at"] == "2020-01-01T00:00:00+00:00"
        assert loaded["updated_at"] == "2020-01-01T00:00:00+00:00"

    def test_save_leaves_no_temp_files(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        assert [p.name for p in tmp_path.iterdir()] == ["job.json"]

    def test_load_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            job.load(tmp_path / "absent.json")

    def test_load_invalid_json_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        path.write_text("{not json", encoding="utf-8")

        with pytest.raises(ValueError, match="Invalid job JSON"):
            job.load(path)

    def test_load_non_object_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        path.write_text("[]", encoding="utf-8")

        with pytest.raises(ValueError, match="must contain a JSON object"):
            job.load(path)

    @pytest.mark.parametrize("key", job.REQUIRED_KEYS)
    def test_save_missing_required_key_raises(self, tmp_path: Path, key: str) -> None:
        data = _state()
        del data[key]

        with pytest.raises(ValueError, match=key):
            job.save(tmp_path / "job.json", data)

    @pytest.mark.parametrize("key", ["notes", "qbit_host_path", "cli_source_path"])
    def test_load_rejects_unknown_key(self, tmp_path: Path, key: str) -> None:
        path = tmp_path / "job.json"
        path.write_text(json.dumps(_state(**{key: "hello"})), encoding="utf-8")

        with pytest.raises(ValueError, match=f"unknown keys: {key}"):
            job.load(path)

    def test_load_rejects_unknown_stage(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        path.write_text(json.dumps(_state(stage="bogus")), encoding="utf-8")

        with pytest.raises(ValueError, match="Unknown job stage"):
            job.load(path)

    def test_load_migrates_legacy_keys(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        legacy = _state()
        del legacy["runtime_root"]
        legacy["media_root"] = "/media/legacy"
        legacy["source"] = "/downloads/release"
        path.write_text(json.dumps(legacy), encoding="utf-8")

        loaded = job.load(path)

        assert loaded["runtime_root"] == "/media/legacy"
        assert loaded["source_path"] == "/downloads/release"
        assert "media_root" not in loaded
        assert "source" not in loaded

    def test_save_is_json_serializable(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        json.loads(path.read_text(encoding="utf-8"))


class TestUpdate:
    """Tests for update."""

    def test_update_merges_and_bumps_timestamp(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(created_at="2020-01-01T00:00:00+00:00"))

        updated = job.update(path, stage="stage", candidate_root="/tmp/candidate")

        assert updated["stage"] == "stage"
        assert updated["candidate_root"] == "/tmp/candidate"
        assert updated["job_id"] == "frieren-s01"
        assert updated["created_at"] == "2020-01-01T00:00:00+00:00"
        assert updated["updated_at"] != updated["created_at"]
        assert job.load(path)["stage"] == "stage"

    def test_update_clears_verify_status(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(verify_status="passed"))

        updated = job.update(path, verify_status=None)

        assert updated["verify_status"] is None

    @pytest.mark.parametrize("root", ["runtime_root", "staging_root", "library_root"])
    def test_update_rejects_bound_roots(self, tmp_path: Path, root: str) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError, match=root):
            job.update(path, **{root: "/elsewhere"})

        assert path.read_text(encoding="utf-8") == before

    def test_update_rejects_unknown_key(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError, match="Cannot update job keys: notes"):
            job.update(path, notes="hello")

        assert path.read_text(encoding="utf-8") == before

    def test_update_rejects_stage_regression(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(stage="verify"))

        with pytest.raises(ValueError, match="may not regress"):
            job.update(path, stage="organize")

    def test_update_rejects_unknown_stage(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        with pytest.raises(ValueError, match="Unknown job stage"):
            job.update(path, stage="bogus")


class TestSetStage:
    """Tests for the forward-only stage helper."""

    def test_advances_forward(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        state = job.set_stage(path, "stage")

        assert state["stage"] == "stage"
        assert job.load(path)["stage"] == "stage"

    @pytest.mark.parametrize("stage", ["download", "verify"])
    def test_never_moves_backwards(self, tmp_path: Path, stage: str) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(stage="verify"))
        before = path.read_text(encoding="utf-8")

        state = job.set_stage(path, stage)

        assert state["stage"] == "verify"
        assert path.read_text(encoding="utf-8") == before

    def test_unknown_stage_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        with pytest.raises(ValueError, match="Unknown job stage"):
            job.set_stage(path, "bogus")


class TestRoots:
    """Tests for the root guard and deterministic id."""

    def test_ensure_root_accepts_matching_path(self, tmp_path: Path) -> None:
        root = tmp_path / "staging"

        assert job.ensure_root(_state(staging_root=str(root)), "staging_root", root) == str(
            root.resolve()
        )

    def test_ensure_root_rejects_other_path(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="does not match"):
            job.ensure_root(
                _state(staging_root=str(tmp_path / "bound")),
                "staging_root",
                tmp_path / "other",
            )

    def test_deterministic_id_is_hash_prefix(self) -> None:
        assert job.deterministic_id("0123456789abcdef") == "0123456789ab"


class TestBind:
    """Tests for the bind helper."""

    def _bind(self, path: Path, tmp_path: Path, **overrides: Any) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "notion_page_id": "page-1",
            "qbit_hash": "abc123",
            "runtime_root": str(tmp_path / "job"),
            "staging_root": str(tmp_path / "staging"),
            "library_root": str(tmp_path / "library"),
        }
        fields.update(overrides)
        return job.bind(path, **fields)

    def test_creates_job_with_deterministic_id(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"

        state = self._bind(path, tmp_path)

        assert state["job_id"] == job.deterministic_id("abc123")
        assert state["stage"] == "download"
        assert state["notion_page_id"] == "page-1"
        assert state["qbit_hash"] == "abc123"
        assert state["runtime_root"] == str((tmp_path / "job").resolve())
        assert state["staging_root"] == str((tmp_path / "staging").resolve())
        assert state["library_root"] == str((tmp_path / "library").resolve())
        assert job.load(path) == state

    def test_preserves_existing_id_and_stage(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(job_id="keep-me", stage="verify"))

        state = self._bind(path, tmp_path)

        assert state["job_id"] == "keep-me"
        assert state["stage"] == "verify"

    def test_sets_download_when_stage_missing(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        path.write_text(
            json.dumps({"job_id": "keep-me", "runtime_root": str(tmp_path)}),
            encoding="utf-8",
        )

        state = self._bind(path, tmp_path)

        assert state["job_id"] == "keep-me"
        assert state["stage"] == "download"

    def test_overwrites_roots(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(
            path,
            _state(notion_page_id="page-1", qbit_hash="abc123", library_root="/old"),
        )

        state = self._bind(path, tmp_path)

        assert state["notion_page_id"] == "page-1"
        assert state["qbit_hash"] == "abc123"
        assert state["library_root"] == str((tmp_path / "library").resolve())

    def test_optional_fields_written_only_when_given(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(qbit_name="kept"))

        state = self._bind(path, tmp_path)

        assert state["qbit_name"] == "kept"
        assert "tmdb_id" not in state

        state = self._bind(path, tmp_path, qbit_name="Release", tmdb_id=123)

        assert state["qbit_name"] == "Release"
        assert state["tmdb_id"] == 123

    def test_source_path_accepted_without_existing(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        missing = tmp_path / "absent" / "release"

        state = self._bind(path, tmp_path, source_path=str(missing))

        assert state["source_path"] == str(missing)

    def test_relative_path_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"

        with pytest.raises(ValueError, match="source_path must be an absolute path string"):
            self._bind(path, tmp_path, source_path="relative/path")

        assert not path.exists()

    def test_job_id_argument_used_when_creating(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"

        state = self._bind(path, tmp_path, job_id="fixed-id")

        assert state["job_id"] == "fixed-id"

    def test_rebind_with_different_ids_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(notion_page_id="page-1", qbit_hash="abc123"))
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError, match="notion_page_id"):
            self._bind(path, tmp_path, notion_page_id="page-2")
        with pytest.raises(ValueError, match="qbit_hash"):
            self._bind(path, tmp_path, qbit_hash="other")

        assert path.read_text(encoding="utf-8") == before

    def test_rebind_with_same_ids_allowed(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(notion_page_id="page-1", qbit_hash="abc123"))

        state = self._bind(path, tmp_path)

        assert state["notion_page_id"] == "page-1"
        assert state["qbit_hash"] == "abc123"

    @pytest.mark.parametrize("root", ["runtime_root", "staging_root", "library_root"])
    @pytest.mark.parametrize("value", ["", "."])
    def test_invalid_root_raises_before_write(self, tmp_path: Path, root: str, value: str) -> None:
        path = tmp_path / "job.json"

        with pytest.raises(ValueError, match=f"{root} must not be empty"):
            self._bind(path, tmp_path, **{root: value})

        assert not path.exists()

    def test_invalid_root_keeps_existing_job_untouched(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError):
            self._bind(path, tmp_path, library_root="")

        assert path.read_text(encoding="utf-8") == before

    def test_merge_does_not_write(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"

        state = job.merge(
            path,
            notion_page_id="page-1",
            qbit_hash="abc123",
            runtime_root=str(tmp_path / "job"),
            staging_root=str(tmp_path / "staging"),
            library_root=str(tmp_path / "library"),
        )

        assert state["stage"] == "download"
        assert not path.exists()


class TestHistory:
    """Tests for append_history, host stamping and optional history keys."""

    def test_append_history_adds_utc_timestamped_entry(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        job.append_history(path, task="stage", detail="copied 2 files", outcome="ok")

        history = job.load(path)["history"]
        assert len(history) == 1
        entry = history[0]
        assert entry["task"] == "stage"
        assert entry["detail"] == "copied 2 files"
        assert entry["outcome"] == "ok"
        assert entry["ts"].endswith("+00:00")

    def test_append_history_caps_at_50_dropping_oldest(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())

        for index in range(55):
            job.append_history(path, task="t", detail=f"d-{index}", outcome="ok")

        history = job.load(path)["history"]
        assert len(history) == 50
        assert history[0]["detail"] == "d-5"
        assert history[-1]["detail"] == "d-54"

    def test_append_history_preserves_existing_entries(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state(history=[{"task": "old", "detail": "x", "outcome": "ok", "ts": "t"}]))

        job.append_history(path, task="new", detail="y", outcome="fail")

        history = job.load(path)["history"]
        assert [entry["task"] for entry in history] == ["old", "new"]

    def test_load_accepts_optional_history_host_keys(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        state = _state(
            history=[
                {"task": "t", "detail": "d", "outcome": "ok", "ts": "2019-01-01T00:00:00+00:00"}
            ],
            last_host="worker-1",
            last_op_ts="2020-01-01T00:00:00+00:00",
        )
        path.write_text(json.dumps(state), encoding="utf-8")

        loaded = job.load(path)

        assert loaded["history"][0]["task"] == "t"
        assert loaded["last_host"] == "worker-1"
        assert loaded["last_op_ts"] == "2020-01-01T00:00:00+00:00"

    def test_stamp_host_records_node_and_timestamp(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())
        monkeypatch.setattr(job, "_hostname", lambda: "box-7")

        state = job.stamp_host(path)

        assert state["last_host"] == "box-7"
        assert state["last_op_ts"].endswith("+00:00")
        loaded = job.load(path)
        assert loaded["last_host"] == "box-7"
        assert loaded["last_op_ts"] == state["last_op_ts"]


def test_flat_job_path_helpers(tmp_path: Path) -> None:
    assert job.jobs_dir(tmp_path) == tmp_path / ".media-curator" / "jobs"
    assert job.job_path(tmp_path, "abc123") == (
        tmp_path / ".media-curator" / "jobs" / "abc123.json"
    )
    assert job.staging_dir(tmp_path, "abc123") == (
        tmp_path / ".media-curator" / "staging" / "abc123"
    )


class TestHostGuard:
    """Host race guard on job mutations."""

    def test_same_host_passes(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from datetime import UTC, datetime

        path = tmp_path / "job.json"
        job.save(path, _state(last_host="box-a", last_op_ts="2026-12-30T10:00:00+00:00"))
        monkeypatch.setattr(job, "_hostname", lambda: "box-a")
        monkeypatch.setattr(job, "_now", lambda: datetime(2026, 12, 30, 10, 5, tzinfo=UTC))

        assert job.guard_host(path)["last_host"] == "box-a"

    def test_other_host_within_window_rejected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from datetime import UTC, datetime

        path = tmp_path / "job.json"
        job.save(path, _state(last_host="box-a", last_op_ts="2026-12-30T10:00:00+00:00"))
        monkeypatch.setattr(job, "_hostname", lambda: "box-b")
        monkeypatch.setattr(job, "_now", lambda: datetime(2026, 12, 30, 10, 10, tzinfo=UTC))

        with pytest.raises(ValueError, match="box-a") as exc_info:
            job.guard_host(path)

        message = str(exc_info.value)
        assert "box-b" in message
        assert "2026-12-30T10:00:00+00:00" in message

    def test_other_host_after_window_passes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from datetime import UTC, datetime

        path = tmp_path / "job.json"
        job.save(path, _state(last_host="box-a", last_op_ts="2026-12-30T10:00:00+00:00"))
        monkeypatch.setattr(job, "_hostname", lambda: "box-b")
        monkeypatch.setattr(job, "_now", lambda: datetime(2026, 12, 30, 10, 31, tzinfo=UTC))

        assert job.guard_host(path)["last_host"] == "box-a"

    def test_missing_host_fields_pass(self, tmp_path: Path) -> None:
        path = tmp_path / "job.json"
        job.save(path, _state())
        assert job.guard_host(path)["job_id"] == "frieren-s01"
