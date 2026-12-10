"""Unit tests for campaign state helpers."""

import json
from pathlib import Path
from typing import Any

import pytest

from media_curator import campaign


def _state(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "campaign_id": "frieren-s01",
        "stage": "download",
        "campaign_root": "/media/anime",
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
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(qbit_name="hello zip"))

        loaded = campaign.load(path)

        assert loaded["campaign_id"] == "frieren-s01"
        assert loaded["qbit_name"] == "hello zip"

    def test_timestamps_added_when_missing(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())

        loaded = campaign.load(path)

        assert loaded["created_at"].endswith("+00:00")
        assert loaded["updated_at"] == loaded["created_at"]

    def test_existing_timestamps_kept(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(created_at="2020-01-01T00:00:00+00:00"))

        loaded = campaign.load(path)

        assert loaded["created_at"] == "2020-01-01T00:00:00+00:00"
        assert loaded["updated_at"] == "2020-01-01T00:00:00+00:00"

    def test_save_leaves_no_temp_files(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())

        assert [p.name for p in tmp_path.iterdir()] == ["campaign.json"]

    def test_load_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            campaign.load(tmp_path / "absent.json")

    def test_load_invalid_json_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        path.write_text("{not json", encoding="utf-8")

        with pytest.raises(ValueError, match="Invalid campaign JSON"):
            campaign.load(path)

    def test_load_non_object_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        path.write_text("[]", encoding="utf-8")

        with pytest.raises(ValueError, match="must contain a JSON object"):
            campaign.load(path)

    @pytest.mark.parametrize("key", campaign.REQUIRED_KEYS)
    def test_save_missing_required_key_raises(self, tmp_path: Path, key: str) -> None:
        data = _state()
        del data[key]

        with pytest.raises(ValueError, match=key):
            campaign.save(tmp_path / "campaign.json", data)

    def test_load_rejects_unknown_key(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        path.write_text(json.dumps(_state(notes="hello")), encoding="utf-8")

        with pytest.raises(ValueError, match="unknown keys: notes"):
            campaign.load(path)

    def test_load_rejects_unknown_stage(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        path.write_text(json.dumps(_state(stage="bogus")), encoding="utf-8")

        with pytest.raises(ValueError, match="Unknown campaign stage"):
            campaign.load(path)

    def test_load_migrates_legacy_keys(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        legacy = _state()
        del legacy["campaign_root"]
        legacy["media_root"] = "/media/legacy"
        legacy["source"] = "/downloads/release"
        path.write_text(json.dumps(legacy), encoding="utf-8")

        loaded = campaign.load(path)

        assert loaded["campaign_root"] == "/media/legacy"
        assert loaded["agent_content_path"] == "/downloads/release"
        assert "media_root" not in loaded
        assert "source" not in loaded

    def test_save_is_json_serializable(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())

        json.loads(path.read_text(encoding="utf-8"))


class TestUpdate:
    """Tests for update."""

    def test_update_merges_and_bumps_timestamp(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(created_at="2020-01-01T00:00:00+00:00"))

        updated = campaign.update(path, stage="stage", candidate_root="/tmp/candidate")

        assert updated["stage"] == "stage"
        assert updated["candidate_root"] == "/tmp/candidate"
        assert updated["campaign_id"] == "frieren-s01"
        assert updated["created_at"] == "2020-01-01T00:00:00+00:00"
        assert updated["updated_at"] != updated["created_at"]
        assert campaign.load(path)["stage"] == "stage"

    def test_update_clears_verify_status(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(verify_status="passed"))

        updated = campaign.update(path, verify_status=None)

        assert updated["verify_status"] is None

    @pytest.mark.parametrize("root", ["campaign_root", "staging_root", "library_root"])
    def test_update_rejects_bound_roots(self, tmp_path: Path, root: str) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError, match=root):
            campaign.update(path, **{root: "/elsewhere"})

        assert path.read_text(encoding="utf-8") == before

    def test_update_rejects_unknown_key(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError, match="Cannot update campaign keys: notes"):
            campaign.update(path, notes="hello")

        assert path.read_text(encoding="utf-8") == before

    def test_update_rejects_stage_regression(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(stage="verify"))

        with pytest.raises(ValueError, match="may not regress"):
            campaign.update(path, stage="organize")

    def test_update_rejects_unknown_stage(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())

        with pytest.raises(ValueError, match="Unknown campaign stage"):
            campaign.update(path, stage="bogus")


class TestSetStage:
    """Tests for the forward-only stage helper."""

    def test_advances_forward(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())

        state = campaign.set_stage(path, "stage")

        assert state["stage"] == "stage"
        assert campaign.load(path)["stage"] == "stage"

    @pytest.mark.parametrize("stage", ["download", "verify"])
    def test_never_moves_backwards(self, tmp_path: Path, stage: str) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(stage="verify"))
        before = path.read_text(encoding="utf-8")

        state = campaign.set_stage(path, stage)

        assert state["stage"] == "verify"
        assert path.read_text(encoding="utf-8") == before

    def test_unknown_stage_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())

        with pytest.raises(ValueError, match="Unknown campaign stage"):
            campaign.set_stage(path, "bogus")


class TestRoots:
    """Tests for the root guard and deterministic id."""

    def test_ensure_root_accepts_matching_path(self, tmp_path: Path) -> None:
        root = tmp_path / "staging"

        assert campaign.ensure_root(_state(staging_root=str(root)), "staging_root", root) == str(
            root.resolve()
        )

    def test_ensure_root_rejects_other_path(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="does not match"):
            campaign.ensure_root(
                _state(staging_root=str(tmp_path / "bound")),
                "staging_root",
                tmp_path / "other",
            )

    def test_deterministic_id_is_hash_prefix(self) -> None:
        assert campaign.deterministic_id("0123456789abcdef") == "0123456789ab"


class TestBind:
    """Tests for the bind helper."""

    def _bind(self, path: Path, tmp_path: Path, **overrides: Any) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "notion_page_id": "page-1",
            "qbit_hash": "abc123",
            "campaign_root": str(tmp_path / "campaign"),
            "staging_root": str(tmp_path / "staging"),
            "library_root": str(tmp_path / "library"),
        }
        fields.update(overrides)
        return campaign.bind(path, **fields)

    def test_creates_campaign_with_deterministic_id(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"

        state = self._bind(path, tmp_path)

        assert state["campaign_id"] == campaign.deterministic_id("abc123")
        assert state["stage"] == "download"
        assert state["notion_page_id"] == "page-1"
        assert state["qbit_hash"] == "abc123"
        assert state["campaign_root"] == str((tmp_path / "campaign").resolve())
        assert state["staging_root"] == str((tmp_path / "staging").resolve())
        assert state["library_root"] == str((tmp_path / "library").resolve())
        assert campaign.load(path) == state

    def test_preserves_existing_id_and_stage(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(campaign_id="keep-me", stage="verify"))

        state = self._bind(path, tmp_path)

        assert state["campaign_id"] == "keep-me"
        assert state["stage"] == "verify"

    def test_sets_download_when_stage_missing(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        path.write_text(
            json.dumps({"campaign_id": "keep-me", "campaign_root": str(tmp_path)}),
            encoding="utf-8",
        )

        state = self._bind(path, tmp_path)

        assert state["campaign_id"] == "keep-me"
        assert state["stage"] == "download"

    def test_overwrites_roots(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(
            path,
            _state(notion_page_id="page-1", qbit_hash="abc123", library_root="/old"),
        )

        state = self._bind(path, tmp_path)

        assert state["notion_page_id"] == "page-1"
        assert state["qbit_hash"] == "abc123"
        assert state["library_root"] == str((tmp_path / "library").resolve())

    def test_optional_fields_written_only_when_given(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(qbit_name="kept"))

        state = self._bind(path, tmp_path)

        assert state["qbit_name"] == "kept"
        assert "tmdb_id" not in state

        state = self._bind(path, tmp_path, qbit_name="Release", tmdb_id=123)

        assert state["qbit_name"] == "Release"
        assert state["tmdb_id"] == 123

    def test_agent_content_path_accepted_without_existing(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        missing = tmp_path / "absent" / "release"

        state = self._bind(path, tmp_path, agent_content_path=str(missing))

        assert state["agent_content_path"] == str(missing)

    @pytest.mark.parametrize("name", ["agent_content_path", "qbit_content_path"])
    def test_relative_content_path_rejected(self, tmp_path: Path, name: str) -> None:
        path = tmp_path / "campaign.json"

        with pytest.raises(ValueError, match=f"{name} must be an absolute path string"):
            self._bind(path, tmp_path, **{name: "relative/path"})

        assert not path.exists()

    def test_campaign_id_argument_used_when_creating(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"

        state = self._bind(path, tmp_path, campaign_id="fixed-id")

        assert state["campaign_id"] == "fixed-id"

    def test_rebind_with_different_ids_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(notion_page_id="page-1", qbit_hash="abc123"))
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError, match="notion_page_id"):
            self._bind(path, tmp_path, notion_page_id="page-2")
        with pytest.raises(ValueError, match="qbit_hash"):
            self._bind(path, tmp_path, qbit_hash="other")

        assert path.read_text(encoding="utf-8") == before

    def test_rebind_with_same_ids_allowed(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(notion_page_id="page-1", qbit_hash="abc123"))

        state = self._bind(path, tmp_path)

        assert state["notion_page_id"] == "page-1"
        assert state["qbit_hash"] == "abc123"

    @pytest.mark.parametrize("root", ["campaign_root", "staging_root", "library_root"])
    @pytest.mark.parametrize("value", ["", "."])
    def test_invalid_root_raises_before_write(self, tmp_path: Path, root: str, value: str) -> None:
        path = tmp_path / "campaign.json"

        with pytest.raises(ValueError, match=f"{root} must not be empty"):
            self._bind(path, tmp_path, **{root: value})

        assert not path.exists()

    def test_invalid_root_keeps_existing_campaign_untouched(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())
        before = path.read_text(encoding="utf-8")

        with pytest.raises(ValueError):
            self._bind(path, tmp_path, library_root="")

        assert path.read_text(encoding="utf-8") == before

    def test_merge_does_not_write(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"

        state = campaign.merge(
            path,
            notion_page_id="page-1",
            qbit_hash="abc123",
            campaign_root=str(tmp_path / "campaign"),
            staging_root=str(tmp_path / "staging"),
            library_root=str(tmp_path / "library"),
        )

        assert state["stage"] == "download"
        assert not path.exists()
