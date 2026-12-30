"""Read-only cross-source status: jobs, Notion rows, qBittorrent torrents.

Joins only on stored identifiers (``job.notion_page_id`` and
``job.qbit_hash``). Names are never used for matching.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from media_curator import job as job_state
from media_curator.services.notion import NotionClient
from media_curator.services.qbittorrent import QBitClient

NOTION_DATA_SOURCE_ID = "428494c3-1912-81c9-bc35-000b5d0b5b22"

_PROPERTY_MAP = {
    "名稱": "title",
    "Destination": "destination",
    "季度": "season",
    "發佈年份": "release_year",
    "狀態": "status",
    "Context": "context",
    "TMDB ID": "tmdb_id",
    "備注": "notes",
}

NOTION_READ_PROPERTIES = tuple(_PROPERTY_MAP)
_DOWNLOADING = "Downloading"
_NOTION_COMPLETE_STATES = frozenset({"Downloaded"})


@dataclass
class StatusReport:
    """Aggregated read-only status across every source."""

    notion_rows: list[dict[str, Any]] = field(default_factory=list)
    torrents: list[dict[str, Any]] = field(default_factory=list)
    jobs: list[dict[str, Any]] = field(default_factory=list)
    mismatches: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    unmatched_notion: list[dict[str, Any]] = field(default_factory=list)
    unmatched_torrents: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable view of the report."""
        return asdict(self)


def _plain_text(value: Any) -> str:
    if not isinstance(value, list):
        return ""
    parts: list[str] = []
    for item in value:
        if isinstance(item, dict):
            text = item.get("plain_text")
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def _property_value(prop: Any) -> Any:
    """Extract a plain Python value from one Notion property object."""
    if not isinstance(prop, dict):
        return None
    for key in ("title", "rich_text"):
        if key in prop:
            return _plain_text(prop[key])
    for key in ("select", "status"):
        if key in prop:
            value = prop[key]
            if isinstance(value, dict) and value.get("name") is not None:
                return str(value["name"])
            return None
    if "multi_select" in prop:
        values = prop["multi_select"]
        if isinstance(values, list):
            return [
                str(item["name"])
                for item in values
                if isinstance(item, dict) and item.get("name") is not None
            ]
        return []
    if "number" in prop:
        value = prop["number"]
        return value if isinstance(value, int | float) else None
    if "url" in prop:
        value = prop["url"]
        return value if isinstance(value, str) else None
    return None


def normalize_notion_page(page: dict[str, Any]) -> dict[str, Any]:
    """Flatten a Notion page into snake_case keys used by the report."""
    properties = page.get("properties")
    if not isinstance(properties, dict):
        properties = {}
    page_id = page.get("id")
    row: dict[str, Any] = {"page_id": page_id if isinstance(page_id, str) else None}
    for source, target in _PROPERTY_MAP.items():
        row[target] = _property_value(properties.get(source))
    return row


def _load_jobs(
    *,
    job_path: Path | None,
    runtime_root: Path | None,
    warnings: list[str],
    errors: list[str],
) -> list[dict[str, Any]]:
    if job_path is not None:
        try:
            return [job_state.load(job_path)]
        except (OSError, ValueError) as exc:
            errors.append(f"Failed to load job {job_path}: {exc}")
            return []
    if runtime_root is None:
        return []
    jobs_dir = job_state.jobs_dir(runtime_root)
    if not jobs_dir.is_dir():
        errors.append(f"Jobs directory missing or unreadable: {jobs_dir}")
        return []
    try:
        paths = sorted(jobs_dir.glob("*.json"))
    except OSError as exc:
        errors.append(f"Jobs directory unreadable: {jobs_dir}: {exc}")
        return []
    loaded: list[dict[str, Any]] = []
    for path in paths:
        try:
            loaded.append(job_state.load(path))
        except (OSError, ValueError) as exc:
            warnings.append(f"Skipped corrupt job {path}: {exc}")
    return loaded


def _fetch_notion_rows(
    client: NotionClient,
    data_source_id: str,
    errors: list[str],
) -> list[dict[str, Any]] | None:
    """Return the complete normalized snapshot, or ``None`` when the source failed.

    The snapshot is unfiltered so joins and mismatch detection see every row;
    output filters are applied later.
    """
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    try:
        while True:
            response = client.query_data_source(
                data_source_id,
                filter_value=None,
                start_cursor=cursor,
                property_names=list(NOTION_READ_PROPERTIES),
            )
            results = response.get("results")
            if isinstance(results, list):
                rows.extend(
                    normalize_notion_page(item) for item in results if isinstance(item, dict)
                )
            if not response.get("has_more"):
                break
            next_cursor = response.get("next_cursor")
            if not isinstance(next_cursor, str):
                break
            cursor = next_cursor
    except Exception as exc:  # external source: keep partial data on any failure
        errors.append(f"Notion query failed: {exc}")
        return None
    return rows


def _fetch_torrents(
    client: QBitClient,
    errors: list[str],
) -> list[dict[str, Any]] | None:
    """Return the complete torrent snapshot, or ``None`` when the source failed."""
    try:
        statuses = client.torrents()
    except Exception as exc:  # external source: keep partial data on any failure
        errors.append(f"qBittorrent query failed: {exc}")
        return None
    torrents = [
        {
            "hash": item.hash,
            "name": item.name,
            "state": item.state,
            "progress": item.progress,
            "completion_on": item.completion_on,
            "content_path": item.content_path,
            "size": item.size,
            "complete": item.is_complete,
        }
        for item in statuses
    ]
    return torrents


def _job_mismatches(
    jobs: list[dict[str, Any]],
    notion_by_id: dict[str, dict[str, Any]],
    torrent_by_hash: dict[str, dict[str, Any]],
    *,
    notion_ok: bool,
    qbit_ok: bool,
) -> list[dict[str, Any]]:
    mismatches: list[dict[str, Any]] = []
    page_has_torrent: dict[str, bool] = {}
    for job in jobs:
        page_id = job.get("notion_page_id")
        torrent_hash = job.get("qbit_hash")
        if isinstance(page_id, str):
            present = isinstance(torrent_hash, str) and torrent_hash in torrent_by_hash
            page_has_torrent[page_id] = page_has_torrent.get(page_id, False) or present
    missing_qbit_pages: set[str] = set()
    for job in jobs:
        job_id = job.get("job_id")
        page_id = job.get("notion_page_id")
        torrent_hash = job.get("qbit_hash")
        notion_row = notion_by_id.get(page_id) if isinstance(page_id, str) else None
        torrent = torrent_by_hash.get(torrent_hash) if isinstance(torrent_hash, str) else None

        if notion_ok and isinstance(page_id, str) and notion_row is None:
            mismatches.append(
                {
                    "kind": "missing_notion_page",
                    "job_id": job_id,
                    "notion_page_id": page_id,
                }
            )
        if qbit_ok and isinstance(torrent_hash, str) and torrent is None:
            page_key = page_id if isinstance(page_id, str) else None
            if page_key is None:
                mismatches.append(
                    {
                        "kind": "missing_qbit_torrent",
                        "job_id": job_id,
                        "qbit_hash": torrent_hash,
                    }
                )
            elif not page_has_torrent.get(page_key, False) and page_key not in missing_qbit_pages:
                missing_qbit_pages.add(page_key)
                mismatches.append(
                    {
                        "kind": "missing_qbit_torrent",
                        "job_id": job_id,
                        "qbit_hash": torrent_hash,
                    }
                )
        if notion_row is not None and torrent is not None:
            notion_status = notion_row.get("status")
            if torrent["complete"] and notion_status == _DOWNLOADING:
                mismatches.append(
                    {
                        "kind": "qbit_complete_notion_downloading",
                        "job_id": job_id,
                        "notion_page_id": page_id,
                        "qbit_hash": torrent_hash,
                    }
                )
            if not torrent["complete"] and notion_status in _NOTION_COMPLETE_STATES:
                mismatches.append(
                    {
                        "kind": "notion_complete_qbit_incomplete",
                        "job_id": job_id,
                        "notion_page_id": page_id,
                        "qbit_hash": torrent_hash,
                    }
                )
        if notion_ok and notion_row is not None and job.get("stage") == "done":
            if notion_row.get("status") != "Done":
                mismatches.append(
                    {
                        "kind": "job_done_notion_incomplete",
                        "job_id": job_id,
                        "notion_page_id": page_id,
                        "notion_status": notion_row.get("status"),
                    }
                )
        if notion_ok and notion_row is not None and job.get("stage") != "done":
            if notion_row.get("status") == "Done":
                mismatches.append(
                    {
                        "kind": "notion_complete_job_not_done",
                        "job_id": job_id,
                        "notion_page_id": page_id,
                        "job_stage": job.get("stage"),
                    }
                )
    return mismatches


def collect_status(
    *,
    runtime_root: Path | None = None,
    job_path: Path | None = None,
    stage: str | None = None,
    notion_status: str | None = None,
    qbit_state: str | None = None,
    notion_client: NotionClient | None = None,
    qbit_client: QBitClient | None = None,
    data_source_id: str = NOTION_DATA_SOURCE_ID,
    include_notion: bool = True,
    include_qbit: bool = True,
    include_jobs: bool = True,
) -> StatusReport:
    """Collect job, Notion and qBittorrent status without mutating anything.

    ``include_notion``/``include_qbit`` mark a source as in scope: an excluded
    source is neither queried nor reported as a missing client.
    """
    report = StatusReport()
    jobs_before = len(report.errors)
    loaded_jobs = (
        _load_jobs(
            job_path=job_path,
            runtime_root=runtime_root,
            warnings=report.warnings,
            errors=report.errors,
        )
        if include_jobs
        else []
    )
    job_source_ok = len(report.errors) == jobs_before
    jobs = loaded_jobs
    if stage is not None:
        jobs = [item for item in jobs if item.get("stage") == stage]
    report.jobs = jobs

    notion_rows: list[dict[str, Any]] | None = None
    if include_notion:
        if notion_client is None:
            report.warnings.append("Notion client not supplied; notion_rows unavailable")
        else:
            notion_rows = _fetch_notion_rows(notion_client, data_source_id, report.errors)
            if notion_rows is not None:
                report.notion_rows = [
                    row
                    for row in notion_rows
                    if notion_status is None or row.get("status") == notion_status
                ]

    torrents: list[dict[str, Any]] | None = None
    if include_qbit:
        if qbit_client is None:
            report.warnings.append("qBittorrent client not supplied; torrents unavailable")
        else:
            torrents = _fetch_torrents(qbit_client, report.errors)
            if torrents is not None:
                report.torrents = [
                    torrent
                    for torrent in torrents
                    if qbit_state is None or torrent["state"] == qbit_state
                ]

    if (
        include_jobs
        and (job_path is not None or runtime_root is not None)
        and job_source_ok
        and not loaded_jobs
        and report.notion_rows
    ):
        root_for_message = runtime_root if runtime_root is not None else job_path
        report.errors.append(
            f"{len(report.notion_rows)} Notion rows but no job records under {root_for_message} "
            "— bind or pass --runtime-root"
        )

    # Joins and mismatch detection use the complete snapshots, never the filtered output.
    notion_by_id = {
        row["page_id"]: row for row in notion_rows or [] if isinstance(row.get("page_id"), str)
    }
    torrent_by_hash = {torrent["hash"]: torrent for torrent in torrents or []}

    report.mismatches = _job_mismatches(
        jobs,
        notion_by_id,
        torrent_by_hash,
        notion_ok=notion_rows is not None,
        qbit_ok=torrents is not None,
    )

    # Unmatched lists only make sense when a job source was requested.
    if include_jobs and (job_path is not None or runtime_root is not None):
        referenced_pages = {
            item["notion_page_id"] for item in jobs if isinstance(item.get("notion_page_id"), str)
        }
        referenced_hashes = {
            item["qbit_hash"] for item in jobs if isinstance(item.get("qbit_hash"), str)
        }
        if notion_rows is not None:
            report.unmatched_notion = [
                row for row in notion_rows if row["page_id"] not in referenced_pages
            ]
        if torrents is not None:
            report.unmatched_torrents = [
                torrent for torrent in torrents if torrent["hash"] not in referenced_hashes
            ]
    return report
