"""Tests for the read-only cross-source status report."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from media_curator import job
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
        property_names: list[str] | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "data_source_id": data_source_id,
                "filter_value": filter_value,
                "start_cursor": start_cursor,
                "property_names": property_names,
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


def _write_job(root: Path, name: str, **fields: Any) -> Path:
    path = root / ".media-curator" / "jobs" / f"{name}.json"
    data: dict[str, Any] = {
        "job_id": name,
        "stage": "download",
        "runtime_root": "/m",
        "staging_root": "/s",
        "library_root": "/l",
        "notion_page_id": "page-1",
        "qbit_hash": "h1",
    }
    data.update(fields)
    job.save(path, data)
    return path


def test_normalize_flattens_common_properties() -> None:
    page = _page(
        "p1",
        **{
            "名稱": _title("Frieren"),
            "Destination": _select("劇集"),
            "季度": {"number": 1},
            "發佈年份": {"number": 2023},
            "狀態": _select("Downloading"),
            "Context": _rich_text("Job ID: x"),
            "TMDB ID": {"number": 209867},
            "備注": _rich_text("user note"),
        },
    )

    assert normalize_notion_page(page) == {
        "page_id": "p1",
        "title": "Frieren",
        "destination": "劇集",
        "season": 1,
        "release_year": 2023,
        "status": "Downloading",
        "context": "Job ID: x",
        "tmdb_id": 209867,
        "notes": "user note",
    }


def test_normalize_missing_properties_are_none() -> None:
    assert normalize_notion_page({}) == {
        "page_id": None,
        "title": None,
        "destination": None,
        "season": None,
        "release_year": None,
        "status": None,
        "context": None,
        "tmdb_id": None,
        "notes": None,
    }


def test_notion_filter_only_shapes_output(tmp_path: Path) -> None:
    pages = [
        _page("p1", **{"狀態": _select("Downloading")}),
        _page("p2", **{"狀態": _select("Done")}),
    ]
    client = _FakeNotion(pages)

    report = collect_status(notion_client=client, notion_status="Downloading")

    assert client.calls[0]["data_source_id"] == NOTION_DATA_SOURCE_ID
    assert client.calls[0]["filter_value"] is None
    assert [row["page_id"] for row in report.notion_rows] == ["p1"]
    assert report.errors == []


def test_filtered_notion_row_does_not_create_missing_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", stage="done", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion(
        [
            _page("p1", **{"狀態": _select("Done")}),
            _page("p2", **{"狀態": _select("Downloading")}),
        ]
    )
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(
        runtime_root=root,
        notion_client=notion,
        qbit_client=qbit,
        notion_status="Downloading",
    )

    assert [row["page_id"] for row in report.notion_rows] == ["p2"]
    assert report.mismatches == []
    assert [row["page_id"] for row in report.unmatched_notion] == ["p2"]


def test_filtered_qbit_torrent_does_not_create_missing_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", stage="done", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p1", **{"狀態": _select("Done")})])
    qbit = _FakeQBit(
        [
            _torrent("h1", state="uploading"),
            _torrent("h2", state="downloading", progress=0.4, completion_on=0),
        ]
    )

    report = collect_status(
        runtime_root=root,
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
    root = tmp_path / "jobs"
    _write_job(root, "one", stage="download")
    _write_job(root, "two", stage="done")

    report = collect_status(runtime_root=root, stage="done")

    assert [item["job_id"] for item in report.jobs] == ["two"]


def test_job_path_loads_one(tmp_path: Path) -> None:
    path = _write_job(tmp_path / "jobs", "one")

    report = collect_status(job_path=path)

    assert [item["job_id"] for item in report.jobs] == ["one"]
    assert report.errors == []


def test_runtime_root_globs_every_job(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one")
    _write_job(root, "two")

    report = collect_status(runtime_root=root)

    assert [item["job_id"] for item in report.jobs] == ["one", "two"]


def test_single_corrupt_job_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "job.json"
    path.write_text("{not json", encoding="utf-8")

    report = collect_status(job_path=path)

    assert report.jobs == []
    assert len(report.errors) == 1
    assert not any("job" in warning.lower() for warning in report.warnings)


def test_corrupt_job_in_root_is_skipped_with_warning(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "good")
    bad = root / ".media-curator" / "jobs" / "bad.json"
    bad.write_text("{not json", encoding="utf-8")

    report = collect_status(runtime_root=root)

    assert [item["job_id"] for item in report.jobs] == ["good"]
    job_warnings = [warning for warning in report.warnings if "job" in warning.lower()]
    assert len(job_warnings) == 1
    assert "bad" in job_warnings[0]
    assert report.errors == []


def test_missing_jobs_directory_is_an_error(tmp_path: Path) -> None:
    root = tmp_path / "wrong-root"
    root.mkdir()

    report = collect_status(runtime_root=root)

    assert report.jobs == []
    assert len(report.errors) == 1
    assert str(root / ".media-curator" / "jobs") in report.errors[0]


def test_unreadable_jobs_path_is_an_error(tmp_path: Path) -> None:
    root = tmp_path / "wrong-root"
    jobs_dir = root / ".media-curator" / "jobs"
    jobs_dir.parent.mkdir(parents=True)
    jobs_dir.write_text("not a directory", encoding="utf-8")

    report = collect_status(runtime_root=root)

    assert report.jobs == []
    assert len(report.errors) == 1
    assert str(jobs_dir) in report.errors[0]


def test_empty_jobs_with_notion_rows_is_an_error(tmp_path: Path) -> None:
    root = tmp_path / "root"
    (root / ".media-curator" / "jobs").mkdir(parents=True)
    notion = _FakeNotion([_page("p1"), _page("p2")])

    report = collect_status(runtime_root=root, notion_client=notion)

    assert len(report.errors) == 1
    assert report.errors[0] == (
        f"2 Notion rows but no job records under {root} — bind or pass --runtime-root"
    )


def test_missing_qbit_torrent_is_page_level_for_multi_job_page(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", notion_page_id="p1", qbit_hash="h1")
    _write_job(root, "two", notion_page_id="p1", qbit_hash="h2")
    notion = _FakeNotion([_page("p1", **{"狀態": _select("Downloading")})])
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(runtime_root=root, notion_client=notion, qbit_client=qbit)

    assert [item["kind"] for item in report.mismatches].count("missing_qbit_torrent") == 0


def test_missing_qbit_torrent_fires_once_when_no_page_torrent_exists(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", notion_page_id="p1", qbit_hash="h1")
    _write_job(root, "two", notion_page_id="p1", qbit_hash="h2")
    notion = _FakeNotion([_page("p1", **{"狀態": _select("Downloading")})])
    qbit = _FakeQBit([_torrent("h9")])

    report = collect_status(runtime_root=root, notion_client=notion, qbit_client=qbit)

    assert [item["kind"] for item in report.mismatches].count("missing_qbit_torrent") == 1


def test_join_uses_stored_ids_not_names(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", stage="done", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p1", **{"名稱": _title("Other"), "狀態": _select("Done")})])
    qbit = _FakeQBit([_torrent("h1", name="Unrelated")])

    report = collect_status(runtime_root=root, notion_client=notion, qbit_client=qbit)

    assert report.mismatches == []
    assert report.unmatched_notion == []
    assert report.unmatched_torrents == []


def test_same_name_never_matches(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p2", **{"名稱": _title("Release"), "狀態": _select("Done")})])
    qbit = _FakeQBit([_torrent("h2", name="Release")])

    report = collect_status(runtime_root=root, notion_client=notion, qbit_client=qbit)

    kinds = sorted(item["kind"] for item in report.mismatches)
    assert kinds == ["missing_notion_page", "missing_qbit_torrent"]
    assert [row["page_id"] for row in report.unmatched_notion] == ["p2"]
    assert [torrent["hash"] for torrent in report.unmatched_torrents] == ["h2"]
    assert report.errors == []


@pytest.mark.parametrize(
    ("stage", "notion_status", "complete", "expected"),
    [
        ("download", "Downloading", True, "qbit_complete_notion_downloading"),
        ("download", "Downloaded", False, "notion_complete_qbit_incomplete"),
        ("download", "Done", True, "notion_complete_job_not_done"),
        ("done", "Organizing", True, "job_done_notion_incomplete"),
    ],
)
def test_mismatch_detection(
    tmp_path: Path,
    stage: str,
    notion_status: str,
    complete: bool,
    expected: str,
) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", stage=stage, notion_page_id="p1", qbit_hash="h1")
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

    report = collect_status(runtime_root=root, notion_client=notion, qbit_client=qbit)

    assert expected in [item["kind"] for item in report.mismatches]
    assert report.errors == []


@pytest.mark.parametrize(
    ("stage", "expected"),
    [("download", True), ("done", False)],
)
def test_notion_complete_job_not_done(tmp_path: Path, stage: str, expected: bool) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", stage=stage, notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([_page("p1", **{"狀態": _select("Done")})])
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(runtime_root=root, notion_client=notion, qbit_client=qbit)

    kinds = [item["kind"] for item in report.mismatches]
    assert ("notion_complete_job_not_done" in kinds) is expected
    assert report.errors == []
    assert report.warnings == []


def test_partial_source_failure_keeps_other_data(tmp_path: Path) -> None:
    root = tmp_path / "jobs"
    _write_job(root, "one", notion_page_id="p1", qbit_hash="h1")
    notion = _FakeNotion([], error=RuntimeError("notion down"))
    qbit = _FakeQBit([_torrent("h1")])

    report = collect_status(runtime_root=root, notion_client=notion, qbit_client=qbit)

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
