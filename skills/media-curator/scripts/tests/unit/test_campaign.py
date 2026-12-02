"""Unit tests for campaign state helpers."""

import json
from pathlib import Path

import pytest

from media_curator import campaign


def _state(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "campaign_id": "frieren-s01",
        "stage": "download",
        "media_root": "/media/anime",
    }
    data.update(overrides)
    return data


class TestSaveAndLoad:
    """Tests for save/load round trip."""

    def test_round_trip_preserves_fields(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(notes="hello zip"))

        loaded = campaign.load(path)

        assert loaded["campaign_id"] == "frieren-s01"
        assert loaded["notes"] == "hello zip"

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

    def test_save_is_json_serializable(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state())

        json.loads(path.read_text(encoding="utf-8"))


class TestUpdate:
    """Tests for update."""

    def test_update_merges_and_bumps_timestamp(self, tmp_path: Path) -> None:
        path = tmp_path / "campaign.json"
        campaign.save(path, _state(created_at="2020-01-01T00:00:00+00:00"))

        updated = campaign.update(path, stage="stage", staging_root="/tmp/stage")

        assert updated["stage"] == "stage"
        assert updated["staging_root"] == "/tmp/stage"
        assert updated["campaign_id"] == "frieren-s01"
        assert updated["created_at"] == "2020-01-01T00:00:00+00:00"
        assert updated["updated_at"] != updated["created_at"]
        assert campaign.load(path)["stage"] == "stage"
