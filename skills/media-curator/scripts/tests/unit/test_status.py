"""Tests for the read-only cross-source status report."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from media_curator import campaign
from media_curator.services.qbittorrent import TorrentStatus
from media_curator.status import (
    NOTION_DATA_SOURCE_ID,
    collect_status,
    normalize_notion_page,
)


class _FakeNotion:
    """Stub Notion client recording queries."""

    def __init__(self, pages: list[dict[str, Any]], error: Exception | None = None) -> None:
        self.pages = pages
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def query_data_source(
        self,
        data_source_id: str,
        *,
        filter_value: dict[str, Any] | None = None,
        start_cursor: str | None = None,
        sorts: list[dict[str, str]] | None = None,
        page_size: int = 100,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "data_source_id": data_source_id,
                "filter_value": filter_value,
                "start_cursor": start_cursor,
            }
        )
        if self.error is not None:
            raise self.error
        return {"results": self.pages, "has_more": False}


class _FakeQBit:
    """Stub qBittorrent client."""

    def __init__(self, torrents: list[TorrentStatus], error: Exception | None = None) -> None:
        self._torrents = torrents
        self.error = error

    def torrents(self, hashes: list[str] | None = None) -> list[TorrentStatus]:
        if self.error is not None:
            raise self.error
        return list(self._torrents)


def _page(page_id: str, **properties: Any) -> dict[str, Any]:
    return {"id": page_id, "properties": properties}


def _title(text: str) -> dict[str, Any]:
    return {"title": [{"plain_text": text}]}


def _rich_text(text: str) -> dict[str, Any]:
    return {"rich_text": [{"plain_text": text}]}


def _select(name: str) -> dict[str, Any]:
    return {"select": {"name": name}}


def _torrent(torrent_hash: str, **overrides: object) -> TorrentStatus:
    value: dict[str, object] = {
        "hash": torrent_hash,
        "name": "Release",
        "state": "uploading",
        "progress": 1.0,
        "completion_on": 1,
        "content_path": "/downloads/Release",
        "size": 10,
    }
    value.update(overrides)
    return TorrentStatus.from_dict(value)


def _write_campaign(root: Path, name: str, **fields: Any) -> Path:
    path = root / name / "campaign.json"
    data: dict[str, Any] = {
        "campaign_id": name,
        "stage": "download",
        "campaign_root": "/m",
        "staging_root": "/s",
        "library_root": "/l",
        "notion_page_id": "page-1",
        "qbit_hash": "h1",
    }
    data.update(fields)
    campaign.save(path, data)
    return path


def test_normalize_flattens_common_properties() -> None:
    page = _page(
        "p1",
        **{
            "名稱": _title("Frieren"),
            "類型": _select("劇集"),
            "季度": {"number": 1},
            "發佈年份": {"number": 2023},
            "狀態": _select("下載中"),
            "Context": _rich_text("Campaign ID: x"),
            "TMDB ID": {"number": 209867},
            "備注": _rich_text("user note"),
        },
    )

    assert normalize_notion_page(page) == {
        "page_id": "p1",
        "title": "Frieren",
        "type": "劇集",
        "season": 1,
        "release_year": 2023,
        "status": "下載中",
        "context": "Campaign ID: x",
        "tmdb_id": 209867,
        "notes": "user note",
    }


def test_normalize_missing_properties_are_none() -> None:
    assert normalize_notion_page({}) == {
        "page_id": None,
        "title": None,
        "type": None,
        "season": None,
        "release_year": None,
        "status": None,
        "context": None,
        "tmdb_id": None,
        "notes": None,
    }


def test_notion_filter_only_shapes_output(tmp_path: Path) -> None:
    pages = [
        _page("p1", **{"狀態": _select("下載中")}),
        _page("p2", **{"狀態": _select("完成")}),
    ]
    client = _FakeNotion(pages)

    report = collect_status(notion_client=client, notion_status="下載中")

    assert client.calls[0]["data_source_id"] == NOTION_DATA_SOURCE_ID
    assert client.calls[0]["filter_value"] is None
    assert [row["page_id"] for row in report.notion_rows] == ["p1"]
    assert report.errors == []


def test_filtered_notion_row_does_not_create_missing_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", stage="done", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion(
        [
            _page("p1", **{"狀態": _select("完成")}),
            _page("p2", **{"狀態": _select("下載中")}),
        ]
    )
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(
        campaign_root=root,
        notion_client=notion,
        qbit_client=qbit,
        notion_status="下載中",
    )

    assert [row["page_id"] for row in report.notion_rows] == ["p2"]
    assert report.mismatches == []
    assert [row["page_id"] for row in report.unmatched_notion] == ["p2"]


def test_filtered_qbit_torrent_does_not_create_missing_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", stage="done", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p1", **{"狀態": _select("完成")})])
    qbit = _FakeQBit(
        [
            _torrent("h1", state="uploading"),
            _torrent("h2", state="downloading", progress=0.4, completion_on=0),
        ]
    )

    report = collect_status(
        campaign_root=root,
        notion_client=notion,
        qbit_client=qbit,
        qbit_state="downloading",
    )

    assert [torrent["hash"] for torrent in report.torrents] == ["h2"]
    assert report.mismatches == []
    assert [torrent["hash"] for torrent in report.unmatched_torrents] == ["h2"]


def test_custom_data_source_id_is_used() -> None:
    client = _FakeNotion([])

    report = collect_status(notion_client=client, data_source_id="custom-source")

    assert client.calls[0]["data_source_id"] == "custom-source"
    assert report.errors == []


def test_qbit_state_filter(tmp_path: Path) -> None:
    client = _FakeQBit(
        [
            _torrent("h1", state="uploading"),
            _torrent("h2", state="downloading", progress=0.4, completion_on=0),
        ]
    )

    report = collect_status(qbit_client=client, qbit_state="downloading")

    assert [torrent["hash"] for torrent in report.torrents] == ["h2"]


def test_stage_filter(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", stage="download")
    _write_campaign(root, "two", stage="done")

    report = collect_status(campaign_root=root, stage="done")

    assert [item["campaign_id"] for item in report.campaigns] == ["two"]


def test_campaign_path_loads_one(tmp_path: Path) -> None:
    path = _write_campaign(tmp_path / "campaigns", "one")

    report = collect_status(campaign_path=path)

    assert [item["campaign_id"] for item in report.campaigns] == ["one"]
    assert report.errors == []


def test_campaign_root_globs_every_campaign(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one")
    _write_campaign(root, "two")

    report = collect_status(campaign_root=root)

    assert [item["campaign_id"] for item in report.campaigns] == ["one", "two"]


def test_single_corrupt_campaign_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "campaign.json"
    path.write_text("{not json", encoding="utf-8")

    report = collect_status(campaign_path=path)

    assert report.campaigns == []
    assert len(report.errors) == 1
    assert not any("campaign" in warning.lower() for warning in report.warnings)


def test_corrupt_campaign_in_root_is_skipped_with_warning(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "good")
    (root / "bad").mkdir(parents=True)
    (root / "bad" / "campaign.json").write_text("{not json", encoding="utf-8")

    report = collect_status(campaign_root=root)

    assert [item["campaign_id"] for item in report.campaigns] == ["good"]
    campaign_warnings = [warning for warning in report.warnings if "campaign" in warning.lower()]
    assert len(campaign_warnings) == 1
    assert "bad" in campaign_warnings[0]
    assert report.errors == []


def test_join_uses_stored_ids_not_names(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", stage="done", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p1", **{"名稱": _title("Other"), "狀態": _select("完成")})])
    qbit = _FakeQBit([_torrent("h1", name="Unrelated")])

    report = collect_status(campaign_root=root, notion_client=notion, qbit_client=qbit)

    assert report.mismatches == []
    assert report.unmatched_notion == []
    assert report.unmatched_torrents == []


def test_same_name_never_matches(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p2", **{"名稱": _title("Release"), "狀態": _select("完成")})])
    qbit = _FakeQBit([_torrent("h2", name="Release")])

    report = collect_status(campaign_root=root, notion_client=notion, qbit_client=qbit)

    kinds = sorted(item["kind"] for item in report.mismatches)
    assert kinds == ["missing_notion_page", "missing_qbit_torrent"]
    assert [row["page_id"] for row in report.unmatched_notion] == ["p2"]
    assert [torrent["hash"] for torrent in report.unmatched_torrents] == ["h2"]
    assert report.errors == []


@pytest.mark.parametrize(
    ("stage", "notion_status", "complete", "expected"),
    [
        ("download", "下載中", True, "qbit_complete_notion_downloading"),
        ("download", "下載完成", False, "notion_complete_qbit_incomplete"),
        ("download", "待字幕", False, "notion_complete_qbit_incomplete"),
        ("download", "完成", True, "notion_complete_campaign_not_done"),
        ("done", "整理中", True, "campaign_done_notion_incomplete"),
    ],
)
def test_mismatch_detection(
    tmp_path: Path,
    stage: str,
    notion_status: str,
    complete: bool,
    expected: str,
) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", stage=stage, notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p1", **{"狀態": _select(notion_status)})])
    qbit = _FakeQBit(
        [
            _torrent(
                "h1",
                state="uploading" if complete else "downloading",
                progress=1.0 if complete else 0.2,
                completion_on=1 if complete else 0,
            )
        ]
    )

    report = collect_status(campaign_root=root, notion_client=notion, qbit_client=qbit)

    assert expected in [item["kind"] for item in report.mismatches]
    assert report.errors == []


@pytest.mark.parametrize(
    ("stage", "expected"),
    [("download", True), ("done", False)],
)
def test_notion_complete_campaign_not_done(tmp_path: Path, stage: str, expected: bool) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", stage=stage, notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p1", **{"狀態": _select("完成")})])
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(campaign_root=root, notion_client=notion, qbit_client=qbit)

    kinds = [item["kind"] for item in report.mismatches]
    assert ("notion_complete_campaign_not_done" in kinds) is expected
    assert report.errors == []
    assert report.warnings == []


def test_partial_source_failure_keeps_other_data(tmp_path: Path) -> None:
    root = tmp_path / "campaigns"
    _write_campaign(root, "one", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([], error=RuntimeError("notion down"))
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(campaign_root=root, notion_client=notion, qbit_client=qbit)

    assert report.notion_rows == []
    assert [torrent["hash"] for torrent in report.torrents] == ["h1"]
    assert len(report.errors) == 1
    assert "notion down" in report.errors[0]
    assert report.mismatches == []
    assert report.unmatched_notion == []


def test_missing_clients_only_warn() -> None:
    report = collect_status()

    assert report.errors == []
    assert len(report.warnings) == 2
    assert report.to_dict()["warnings"] == report.warnings


def test_excluded_sources_do_not_warn() -> None:
    report = collect_status(include_notion=False, include_qbit=False)

    assert report.warnings == []
    assert report.errors == []


def test_include_notion_false_warns_only_for_qbit() -> None:
    report = collect_status(include_notion=False)

    assert report.warnings == ["qBittorrent client not supplied; torrents unavailable"]


def test_excluded_source_with_client_is_not_queried() -> None:
    notion = _FakeNotion([_page("p1")])
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(
        notion_client=notion,
        qbit_client=qbit,
        include_notion=False,
        include_qbit=False,
    )

    assert notion.calls == []
    assert report.notion_rows == []
    assert report.torrents == []
    assert report.warnings == []
