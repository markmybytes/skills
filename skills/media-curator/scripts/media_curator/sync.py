"""Deterministic Notion status synchronization.

Plans and applies the safe subset of status transitions derived from a
:class:`~media_curator.status.StatusReport` snapshot. Rows are joined only on
stored identifiers (``job.notion_page_id`` / ``job.qbit_hash``);
names are never used for matching, and a job whose row cannot be matched
is never written.

Transitions are evaluated in this order, first match wins:

1. qBittorrent complete, Notion ``Todo``/``Downloading``/``Blocked`` -> ``Downloaded``.
2. job ``stage == "done"`` and ``verify_status == "passed"``, Notion not
   ``Done`` -> ``Done``.
3. qBittorrent ``error``/``missingFiles``, Notion not ``Done`` -> ``Blocked``.

Only ``Downloaded``, ``Done`` and ``Blocked`` are written.

``Done`` is terminal except for a re-release: a fresh job bound to the same page
with a different ``qbit_hash`` re-opens ``Done`` to ``Downloaded`` when its
torrent is complete, otherwise to ``Downloading``. That applied transition also
appends a dated redownload remark to the Notion ``Context`` property.
``Blocked`` is not terminal, so a torrent that finishes later recovers to
``Downloaded``. A ``broken`` torrent never triggers ``Blocked``. Mismatches
reported by :mod:`media_curator.status` are carried through for review but never
written.

Re-checks use the same in-memory snapshot, so an edit made in Notion between
the snapshot and the PATCH is not detected. That accepted TOCTOU window is why
only these narrow, monotonic transitions are automated.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from media_curator.services.notion import NotionClient, rich_text, select
from media_curator.status import StatusReport

PENDING_DOWNLOAD = "Todo"
DOWNLOADING = "Downloading"
DOWNLOADED = "Downloaded"
BLOCKED = "Blocked"
DONE = "Done"

_DOWNLOAD_PENDING = frozenset({PENDING_DOWNLOAD, DOWNLOADING})
_REDOWNLOADABLE = _DOWNLOAD_PENDING | {BLOCKED}
_TERMINAL = frozenset({DONE})
_BLOCKING_STATES = frozenset({"error", "missingFiles"})


@dataclass
class SyncReport:
    """Transitions evaluated, planned and applied by one sync pass."""

    checked: list[dict[str, Any]] = field(default_factory=list)
    planned: list[dict[str, Any]] = field(default_factory=list)
    applied: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    mismatches: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable view of the report."""
        return asdict(self)


def _aggregate_evidence(entries: list[tuple[dict[str, Any], dict[str, Any] | None]]) -> str:
    """Aggregate torrent evidence for every job bound to one page."""
    if any(
        torrent is not None and torrent.get("state") in _BLOCKING_STATES for _, torrent in entries
    ):
        return "blocked"
    if any(torrent is None or not torrent.get("complete") for _, torrent in entries):
        return "downloading"
    return "downloaded"


def _target_for_page(
    entries: list[tuple[dict[str, Any], dict[str, Any] | None]],
    row: dict[str, Any],
    *,
    new_entries: list[tuple[dict[str, Any], dict[str, Any] | None]] | None = None,
) -> str | None:
    """Return the next status for one page from all its job/torrent evidence."""
    current = row.get("status")
    evidence = _aggregate_evidence(entries)
    if current == DONE:
        if not new_entries:
            return None
        new_evidence = _aggregate_evidence(new_entries)
        if new_evidence == "downloaded":
            return DOWNLOADED
        if new_evidence == "blocked":
            return BLOCKED
        return DOWNLOADING
    if evidence == "downloaded" and current in _REDOWNLOADABLE:
        return DOWNLOADED
    if (
        all(
            job.get("stage") == "done" and job.get("verify_status") == "passed"
            for job, _ in entries
        )
        and current != DONE
    ):
        return DONE
    if evidence == "blocked":
        return BLOCKED
    if evidence == "downloading":
        if current in (_REDOWNLOADABLE | {BLOCKED}):
            return DOWNLOADING
        return None
    return None


def _target_status(
    job: dict[str, Any],
    row: dict[str, Any],
    torrent: dict[str, Any] | None,
    *,
    is_new_hash: bool = False,
) -> str | None:
    """Single-job compatibility wrapper around :func:`_target_for_page`."""
    return _target_for_page(
        [(job, torrent)], row, new_entries=[(job, torrent)] if is_new_hash else None
    )


def _page_context_text(page: dict[str, Any]) -> str:
    """Extract plain text from a page's ``Context`` rich-text property."""
    properties = page.get("properties")
    if not isinstance(properties, dict):
        return ""
    context = properties.get("Context")
    if not isinstance(context, dict):
        return ""
    items = context.get("rich_text")
    if not isinstance(items, list):
        return ""
    parts: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        text = item.get("plain_text")
        if not isinstance(text, str):
            nested = item.get("text")
            text = nested.get("content") if isinstance(nested, dict) else None
        if isinstance(text, str):
            parts.append(text)
    return "".join(parts)


def _remark_line(torrent_hash: str, torrent: dict[str, Any] | None) -> str:
    """One dated redownload remark line for a torrent hash."""
    name = torrent.get("name") if torrent is not None else None
    remark = f"[{date.today().isoformat()}] redownload: {torrent_hash[:12]}"
    if isinstance(name, str) and name:
        remark += f" ({name})"
    return remark


def _append_redownload_remarks(
    client: NotionClient,
    page_id: str,
    row: dict[str, Any],
    entries: list[tuple[str, dict[str, Any] | None]],
    errors: list[str],
) -> None:
    """Append dated redownload remarks, one line per hash; report failures, never raise."""
    try:
        get_page = getattr(client, "get_page", None)
        if callable(get_page):
            page = get_page(page_id)
            if not isinstance(page, dict):
                raise ValueError("Notion page response is not an object")
            existing = _page_context_text(page)
        else:
            value = row.get("context")
            existing = value if isinstance(value, str) else ""
    except Exception as exc:  # Context read failure must not undo the status write
        errors.append(f"Notion Context read failed for page {page_id}: {exc}")
        return
    remarks = "\n".join(_remark_line(torrent_hash, torrent) for torrent_hash, torrent in entries)
    text = f"{existing}\n{remarks}" if existing else remarks
    try:
        client.update_page_properties(page_id, {"Context": rich_text(text)})
    except Exception as exc:  # Context write failure must not undo the status write
        errors.append(f"Notion Context update failed for page {page_id}: {exc}")


def _append_redownload_remark(
    client: NotionClient,
    page_id: str,
    row: dict[str, Any],
    torrent_hash: str,
    torrent: dict[str, Any] | None,
    errors: list[str],
) -> None:
    """Append one dated redownload remark to ``Context``."""
    _append_redownload_remarks(client, page_id, row, [(torrent_hash, torrent)], errors)


def sync_status(
    report: StatusReport,
    notion_client: NotionClient,
    *,
    dry_run: bool = False,
) -> SyncReport:
    """Plan, and by default apply, safe Notion status transitions.

    Requires the unfiltered snapshots produced by :func:`collect_status`; a
    report already filtered by ``notion_status``/``qbit_state`` breaks joins.
    """
    result = SyncReport(errors=list(report.errors), mismatches=list(report.mismatches))
    notion_by_id = {
        row["page_id"]: row for row in report.notion_rows if isinstance(row.get("page_id"), str)
    }
    torrent_by_hash = {
        torrent["hash"]: torrent
        for torrent in report.torrents
        if isinstance(torrent.get("hash"), str)
    }

    grouped: dict[Any, list[tuple[dict[str, Any], dict[str, Any] | None]]] = {}
    for job in report.jobs:
        page_id = job.get("notion_page_id")
        torrent_hash = job.get("qbit_hash")
        torrent = torrent_by_hash.get(torrent_hash) if isinstance(torrent_hash, str) else None
        grouped.setdefault(page_id, []).append((job, torrent))

    for page_id, entries in grouped.items():
        row = notion_by_id.get(page_id) if isinstance(page_id, str) else None
        current = row.get("status") if row is not None else None
        new_entries: list[tuple[dict[str, Any], dict[str, Any] | None]] | None = None
        if current == DONE and isinstance(page_id, str):
            done_hashes = {
                job.get("qbit_hash")
                for job, _ in entries
                if job.get("stage") == "done" and isinstance(job.get("qbit_hash"), str)
            }
            if done_hashes:
                new_entries = [
                    (job, torrent)
                    for job, torrent in entries
                    if job.get("stage") != "done"
                    and isinstance(job.get("qbit_hash"), str)
                    and job.get("qbit_hash") not in done_hashes
                ] or None
        target = (
            _target_for_page(entries, row, new_entries=new_entries) if row is not None else None
        )

        checks: list[dict[str, Any]] = []
        for job, _ in entries:
            checked = {
                "job_id": job.get("job_id"),
                "notion_page_id": job.get("notion_page_id"),
                "qbit_hash": job.get("qbit_hash"),
                "stage": job.get("stage"),
                "current": current,
                "target": target,
            }
            result.checked.append(checked)
            checks.append(checked)

        rep_job = entries[0][0]
        if current == DONE and new_entries:
            rep_job = new_entries[0][0]
        checked = next(item for item in checks if item["job_id"] == rep_job.get("job_id"))

        if row is None or not isinstance(page_id, str):
            result.skipped.append({**checked, "reason": "unmatched_notion"})
            continue
        if target is None or target == current:
            reason = "terminal" if current in _TERMINAL else "no_transition"
            result.skipped.append({**checked, "reason": reason})
            continue

        write = {
            "job_id": rep_job.get("job_id"),
            "notion_page_id": page_id,
            "from": current,
            "to": target,
        }
        result.planned.append(write)
        if dry_run:
            continue
        try:
            notion_client.update_page_properties(page_id, {"狀態": select(target)})
        except Exception as exc:  # one failed PATCH must not stop the remaining writes
            result.errors.append(f"Notion update failed for page {page_id}: {exc}")
            continue
        result.applied.append(write)
        if current == DONE and new_entries:
            remark_entries = [
                (str(job.get("qbit_hash")), torrent)
                for job, torrent in new_entries
                if isinstance(job.get("qbit_hash"), str)
            ]
            _append_redownload_remarks(notion_client, page_id, row, remark_entries, result.errors)

    return result
