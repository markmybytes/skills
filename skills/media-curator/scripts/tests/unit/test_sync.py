"""Tests for the deterministic Notion status sync engine."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from media_curator.services.notion import NotionError
from media_curator.status import StatusReport
from media_curator.sync import SyncReport, sync_status


class _FakeNotion:
    """Stub Notion client recording property updates."""

    def __init__(
        self,
        fail_pages: set[str] | None = None,
        *,
        context: str = "",
        fail_get_pages: set[str] | None = None,
        fail_context_pages: set[str] | None = None,
    ) -> None:
        self.updates: list[dict[str, Any]] = []
        self.fail_pages = fail_pages or set()
        self.context = context
        self.fail_get_pages = fail_get_pages or set()
        self.fail_context_pages = fail_context_pages or set()

    def get_page(self, page_id: str) -> dict[str, Any]:
        if page_id in self.fail_get_pages:
            raise NotionError(f"read denied {page_id}")
        items = [{"plain_text": self.context}] if self.context else []
        return {"id": page_id, "properties": {"Context": {"rich_text": items}}}

    def update_page_properties(self, page_id: str, properties: dict[str, Any]) -> dict[str, Any]:
        if page_id in self.fail_pages:
            raise NotionError(f"denied {page_id}")
        if page_id in self.fail_context_pages and "Context" in properties:
            raise NotionError(f"context denied {page_id}")
        self.updates.append({"page_id": page_id, "properties": properties})
        return {"id": page_id}


def _job(
    job_id: str = "c1",
    *,
    stage: str = "download",
    page_id: str | None = "p1",
    torrent_hash: str | None = "h1",
    verify_status: str | None = None,
) -> dict[str, Any]:
    return {
        "job_id": job_id,
        "stage": stage,
        "runtime_root": "/media",
        "notion_page_id": page_id,
        "qbit_hash": torrent_hash,
        "verify_status": verify_status,
    }


def _row(page_id: str = "p1", status: str | None = "Downloading") -> dict[str, Any]:
    return {"page_id": page_id, "status": status}


def _torrent(
    torrent_hash: str = "h1",
    *,
    name: str = "Release",
    state: str = "uploading",
    complete: bool = True,
) -> dict[str, Any]:
    return {
        "hash": torrent_hash,
        "name": name,
        "state": state,
        "progress": 1.0 if complete else 0.2,
        "completion_on": 1 if complete else 0,
        "content_path": "/downloads/Release",
        "size": 10,
        "complete": complete,
    }


def _report(
    *,
    jobs: list[dict[str, Any]] | None = None,
    rows: list[dict[str, Any]] | None = None,
    torrents: list[dict[str, Any]] | None = None,
    mismatches: list[dict[str, Any]] | None = None,
) -> StatusReport:
    return StatusReport(
        jobs=list(jobs or []),
        notion_rows=list(rows or []),
        torrents=list(torrents or []),
        mismatches=list(mismatches or []),
    )


@pytest.mark.parametrize("current", ["Todo", "Downloading"])
def test_complete_torrent_marks_downloaded(current: str) -> None:
    client = _FakeNotion()
    report = _report(jobs=[_job()], rows=[_row(status=current)], torrents=[_torrent()])

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Downloaded"]
    assert client.updates[0]["properties"] == {"狀態": {"select": {"name": "Downloaded"}}}


def test_stage_stage_does_not_write_waiting_subtitles() -> None:
    """Staging is no longer an evidence transition; subtitle placement is standalone."""
    client = _FakeNotion()
    report = _report(
        jobs=[_job(stage="stage")],
        rows=[_row(status="Downloaded")],
        torrents=[_torrent()],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "no_transition"


def test_legacy_waiting_subtitles_row_is_not_rewritten_at_stage() -> None:
    """待字幕 remains a legal Notion value but takes no part in the flow."""
    client = _FakeNotion()
    report = _report(
        jobs=[_job(stage="stage")],
        rows=[_row(status="待字幕")],
        torrents=[_torrent()],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []


def test_done_stage_marks_complete() -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job(stage="done", verify_status="passed")],
        rows=[_row(status="Downloaded")],
        torrents=[_torrent()],
    )

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Done"]


def test_done_stage_without_verification_does_not_complete() -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job(stage="done", verify_status=None)],
        rows=[_row(status="Downloaded")],
        torrents=[_torrent()],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "no_transition"


@pytest.mark.parametrize("state", ["error", "missingFiles"])
def test_error_torrent_marks_blocked(state: str) -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job()],
        rows=[_row(status="Downloading")],
        torrents=[_torrent(state=state, complete=False)],
    )

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Blocked"]


def test_blocked_torrent_recovers_when_complete() -> None:
    """blocked is not terminal: a torrent that completes moves to downloaded."""
    client = _FakeNotion()
    report = _report(
        jobs=[_job()],
        rows=[_row(status="Blocked")],
        torrents=[_torrent(complete=True)],
    )

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Downloaded"]


def test_blocked_status_is_not_rewritten() -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job()],
        rows=[_row(status="Blocked")],
        torrents=[_torrent(state="error", complete=False)],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "no_transition"


def test_broken_torrent_does_nothing() -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job()],
        rows=[_row(status="Downloading")],
        torrents=[_torrent(state="broken", complete=False)],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert result.applied == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "no_transition"


@pytest.mark.parametrize(
    ("stage", "state", "complete"),
    [
        ("done", "uploading", True),
        ("stage", "error", False),
        ("verify", "uploading", True),
    ],
)
def test_complete_is_never_overwritten(stage: str, state: str, complete: bool) -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job(stage=stage, verify_status="passed")],
        rows=[_row(status="Done")],
        torrents=[_torrent(state=state, complete=complete)],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "terminal"


def test_already_downloaded_is_skipped() -> None:
    client = _FakeNotion()
    report = _report(jobs=[_job()], rows=[_row(status="Downloaded")], torrents=[_torrent()])

    result = sync_status(report, client)

    assert result.planned == []
    assert result.skipped[0]["reason"] == "no_transition"


def test_unmatched_notion_row_writes_nothing() -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job(page_id="p9")],
        rows=[_row(page_id="p1", status="Downloading")],
        torrents=[_torrent()],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "unmatched_notion"


def test_missing_torrent_writes_nothing() -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job(torrent_hash="h9")],
        rows=[_row(status="Downloading")],
        torrents=[_torrent()],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []


def test_dry_run_plans_without_applying() -> None:
    client = _FakeNotion()
    report = _report(jobs=[_job()], rows=[_row(status="Downloading")], torrents=[_torrent()])

    result = sync_status(report, client, dry_run=True)

    assert [write["to"] for write in result.planned] == ["Downloaded"]
    assert result.applied == []
    assert client.updates == []


def test_failed_patch_continues_remaining_writes() -> None:
    client = _FakeNotion(fail_pages={"p1"})
    report = _report(
        jobs=[
            _job("c1", page_id="p1", torrent_hash="h1"),
            _job("c2", page_id="p2", torrent_hash="h2"),
        ],
        rows=[_row("p1", "Downloading"), _row("p2", "Downloading")],
        torrents=[_torrent("h1"), _torrent("h2")],
    )

    result = sync_status(report, client)

    assert [write["notion_page_id"] for write in result.applied] == ["p2"]
    assert len(result.errors) == 1
    assert "p1" in result.errors[0]


def test_property_payload_is_select_only() -> None:
    client = _FakeNotion()
    report = _report(jobs=[_job()], rows=[_row(status="Downloading")], torrents=[_torrent()])

    sync_status(report, client)

    assert client.updates[0]["properties"] == {"狀態": {"select": {"name": "Downloaded"}}}


def test_reverse_mismatch_is_carried_but_not_written() -> None:
    client = _FakeNotion()
    mismatch = {
        "kind": "notion_complete_job_not_done",
        "job_id": "c1",
        "notion_page_id": "p1",
    }
    report = _report(
        jobs=[_job(stage="download")],
        rows=[_row(status="Done")],
        torrents=[_torrent()],
        mismatches=[mismatch],
    )

    result = sync_status(report, client)

    assert result.mismatches == [mismatch]
    assert result.planned == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "terminal"


def test_snapshot_errors_are_carried() -> None:
    client = _FakeNotion()
    report = _report(jobs=[_job()], rows=[_row(status="Downloading")])
    report.errors.append("Notion query failed: down")
    report.torrents = [_torrent()]

    result = sync_status(report, client)

    assert "Notion query failed: down" in result.errors


def test_rerun_is_idempotent() -> None:
    client = _FakeNotion()
    first = _report(jobs=[_job()], rows=[_row(status="Downloading")], torrents=[_torrent()])

    applied = sync_status(first, client)
    assert len(applied.applied) == 1

    second = _report(jobs=[_job()], rows=[_row(status="Downloaded")], torrents=[_torrent()])
    rerun = sync_status(second, client)

    assert rerun.planned == []
    assert rerun.applied == []
    assert len(client.updates) == 1


def test_to_dict_is_json_serializable() -> None:
    result = sync_status(
        _report(jobs=[_job()], rows=[_row(status="Downloading")], torrents=[_torrent()]),
        _FakeNotion(),
        dry_run=True,
    )

    payload = result.to_dict()

    assert isinstance(result, SyncReport)
    assert payload["planned"] == result.planned
    assert payload["applied"] == []


def test_done_same_hash_stale_evidence_does_not_downgrade() -> None:
    client = _FakeNotion()
    report = _report(
        jobs=[_job(stage="done", verify_status="passed", torrent_hash="h1")],
        rows=[_row(status="Done")],
        torrents=[_torrent("h1", state="missingFiles", complete=False)],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert result.applied == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "terminal"


def _reopen_jobs() -> list[dict[str, Any]]:
    return [
        _job(
            "old",
            stage="done",
            page_id="p1",
            torrent_hash="oldhash000000000000000",
            verify_status="passed",
        ),
        _job("new", stage="download", page_id="p1", torrent_hash="newhashabcdef123456"),
    ]


def test_release_reopen_incomplete_marks_downloading_and_appends_remark() -> None:
    client = _FakeNotion(context="Job ID: old")
    new_hash = "newhashabcdef123456"
    report = _report(
        jobs=_reopen_jobs(),
        rows=[_row(status="Done")],
        torrents=[_torrent(new_hash, name="Release Two", state="downloading", complete=False)],
    )

    result = sync_status(report, client)

    assert result.errors == []
    assert result.planned == [
        {
            "job_id": "new",
            "notion_page_id": "p1",
            "from": "Done",
            "to": "Downloading",
        }
    ]
    assert result.applied == result.planned
    assert client.updates[0]["properties"] == {"狀態": {"select": {"name": "Downloading"}}}
    assert len(client.updates) == 2
    context_text = client.updates[1]["properties"]["Context"]["rich_text"][0]["text"]["content"]
    remark = f"[{date.today().isoformat()}] redownload: newhashabcde (Release Two)"
    assert context_text == f"Job ID: old\n{remark}"


def test_release_reopen_complete_marks_downloaded_and_appends_remark() -> None:
    client = _FakeNotion()
    new_hash = "newhashabcdef123456"
    report = _report(
        jobs=_reopen_jobs(),
        rows=[_row(status="Done")],
        torrents=[_torrent(new_hash, name="", complete=True)],
    )

    result = sync_status(report, client)

    assert result.errors == []
    assert [write["to"] for write in result.applied] == ["Downloaded"]
    assert client.updates[0]["properties"] == {"狀態": {"select": {"name": "Downloaded"}}}
    context_text = client.updates[1]["properties"]["Context"]["rich_text"][0]["text"]["content"]
    assert context_text == f"[{date.today().isoformat()}] redownload: newhashabcde"


def test_release_reopen_dry_run_plans_without_writes() -> None:
    client = _FakeNotion()
    new_hash = "newhashabcdef123456"
    report = _report(
        jobs=_reopen_jobs(),
        rows=[_row(status="Done")],
        torrents=[_torrent(new_hash, complete=False)],
    )

    result = sync_status(report, client, dry_run=True)

    assert [write["to"] for write in result.planned] == ["Downloading"]
    assert result.applied == []
    assert client.updates == []


@pytest.mark.parametrize("failure", ["read", "write"])
def test_release_reopen_context_failure_keeps_status_write(failure: str) -> None:
    client = _FakeNotion(
        fail_get_pages={"p1"} if failure == "read" else None,
        fail_context_pages={"p1"} if failure == "write" else None,
    )
    new_hash = "newhashabcdef123456"
    report = _report(
        jobs=_reopen_jobs(),
        rows=[_row(status="Done")],
        torrents=[_torrent(new_hash, complete=False)],
    )

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Downloading"]
    assert len(result.errors) == 1
    assert "Context" in result.errors[0]
    assert client.updates[0]["properties"] == {"狀態": {"select": {"name": "Downloading"}}}
    assert len(client.updates) == 1


def _multi_jobs() -> list[dict[str, Any]]:
    return [
        _job("j1", page_id="p1", torrent_hash="hash-one" + "0" * 8),
        _job("j2", page_id="p1", torrent_hash="hash-two" + "0" * 8),
    ]


def test_multi_job_page_one_complete_one_incomplete_not_downloaded() -> None:
    client = _FakeNotion()
    h1, h2 = "hash-one" + "0" * 8, "hash-two" + "0" * 8
    report = _report(
        jobs=_multi_jobs(),
        rows=[_row(status="Downloading")],
        torrents=[
            _torrent(h1, complete=True),
            _torrent(h2, state="downloading", complete=False),
        ],
    )

    result = sync_status(report, client)

    assert result.planned == []
    assert client.updates == []
    assert result.skipped[0]["reason"] == "no_transition"


def test_multi_job_page_all_complete_marks_downloaded_once() -> None:
    client = _FakeNotion()
    h1, h2 = "hash-one" + "0" * 8, "hash-two" + "0" * 8
    report = _report(
        jobs=_multi_jobs(),
        rows=[_row(status="Downloading")],
        torrents=[_torrent(h1, complete=True), _torrent(h2, complete=True)],
    )

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Downloaded"]
    assert len(client.updates) == 1


def test_multi_job_page_any_error_blocks() -> None:
    client = _FakeNotion()
    h1, h2 = "hash-one" + "0" * 8, "hash-two" + "0" * 8
    report = _report(
        jobs=_multi_jobs(),
        rows=[_row(status="Downloading")],
        torrents=[
            _torrent(h1, complete=True),
            _torrent(h2, state="missingFiles", complete=False),
        ],
    )

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Blocked"]


def test_multi_job_page_incomplete_todo_becomes_downloading() -> None:
    client = _FakeNotion()
    h1, h2 = "hash-one" + "0" * 8, "hash-two" + "0" * 8
    report = _report(
        jobs=_multi_jobs(),
        rows=[_row(status="Todo")],
        torrents=[
            _torrent(h1, complete=True),
            _torrent(h2, state="downloading", complete=False),
        ],
    )

    result = sync_status(report, client)

    assert [write["to"] for write in result.applied] == ["Downloading"]


def test_multi_job_page_reopen_context_lists_every_hash_line() -> None:
    client = _FakeNotion()
    old_hash = "oldhash" + "0" * 9
    h1 = "newone" + "0" * 10
    h2 = "newtwo" + "0" * 10
    jobs = [
        _job("old", stage="done", page_id="p1", torrent_hash=old_hash, verify_status="passed"),
        _job("n1", page_id="p1", torrent_hash=h1),
        _job("n2", page_id="p1", torrent_hash=h2),
    ]
    report = _report(
        jobs=jobs,
        rows=[_row(status="Done")],
        torrents=[
            _torrent(h1, name="Part One", state="downloading", complete=False),
            _torrent(h2, name="Part Two", state="downloading", complete=False),
        ],
    )

    result = sync_status(report, client)

    assert result.errors == []
    assert [write["to"] for write in result.applied] == ["Downloading"]
    context_text = client.updates[1]["properties"]["Context"]["rich_text"][0]["text"]["content"]
    lines = context_text.splitlines()
    assert len(lines) == 2
    assert h1[:12] in lines[0]
    assert h2[:12] in lines[1]
    assert lines[0] != lines[1]
