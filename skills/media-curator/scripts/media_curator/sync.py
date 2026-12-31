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
appends a dated re-open record to the new job's history. ``Blocked`` is not
terminal, so a torrent that finishes later recovers to ``Downloaded``. A
``broken`` torrent never triggers ``Blocked``. Mismatches reported by
:mod:`media_curator.status` are carried through for review but never written.

After the status write path, matched rows also ensure the ``Torrent Name``
rich-text property carries each bound job's ``qbit_name``: existing lines are
never rewritten, a missing name is appended as one new line. A failure there
lands in ``errors`` and leaves the status write standing.

Re-checks use the same in-memory snapshot, so an edit made in Notion between
the snapshot and the PATCH is not detected. That accepted TOCTOU window is why
only these narrow, monotonic transitions are automated.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from media_curator import job as job_state
from media_curator.services.notion import NotionClient, rich_text, select
from media_curator.status import StatusReport

PENDING_DOWNLOAD = "Todo"
DOWNLOADING = "Downloading"
DOWNLOADED = "Downloaded"
BLOCKED = "Blocked"
DONE = "Done"
TORRENT_NAME_PROPERTY = "Torrent Name"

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


MISSING_TORRENT_REASON = "torrent no longer in qBit"


def _missing_torrent(entries: list[tuple[dict[str, Any], dict[str, Any] | None]]) -> bool:
    """Whether an incomplete job has no matching torrent in qBittorrent."""
    return any(torrent is None and job.get("stage") != "done" for job, torrent in entries)


def _aggregate_evidence(entries: list[tuple[dict[str, Any], dict[str, Any] | None]]) -> str:
    """Aggregate torrent evidence for every job bound to one page."""
    if any(
        torrent is not None and torrent.get("state") in _BLOCKING_STATES for _, torrent in entries
    ):
        return "blocked"
    if _missing_torrent(entries):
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


def _property_text(page: dict[str, Any], property_name: str) -> str:
    """Extract plain text from one page rich-text property."""
    properties = page.get("properties")
    if not isinstance(properties, dict):
        return ""
    prop = properties.get(property_name)
    if not isinstance(prop, dict):
        return ""
    items = prop.get("rich_text")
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


def _ensure_torrent_name(
    client: NotionClient,
    page_id: str,
    names: list[str],
    errors: list[str],
) -> None:
    """Append missing torrent names as new lines; never rewrite existing lines."""
    if not names:
        return
    try:
        page = client.get_page(page_id)
        if not isinstance(page, dict):
            raise ValueError("Notion page response is not an object")
        existing = _property_text(page, TORRENT_NAME_PROPERTY)
    except Exception as exc:  # name read failure must not undo the status write
        errors.append(f"Notion {TORRENT_NAME_PROPERTY} read failed for page {page_id}: {exc}")
        return
    lines = existing.splitlines()
    missing = [name for name in dict.fromkeys(names) if name not in lines]
    if not missing:
        return
    text = existing
    for name in missing:
        if text and not text.endswith("\n"):
            text += "\n"
        text += name
    try:
        client.update_page_properties(page_id, {TORRENT_NAME_PROPERTY: rich_text(text)})
    except Exception as exc:  # name write failure must not undo the status write
        errors.append(f"Notion {TORRENT_NAME_PROPERTY} update failed for page {page_id}: {exc}")


def _job_history_path(job: dict[str, Any]) -> Path | None:
    """Resolve the job file path for a report job, when it names real roots."""
    runtime_root = job.get("runtime_root")
    job_id = job.get("job_id")
    if not isinstance(runtime_root, str) or not runtime_root:
        return None
    if not isinstance(job_id, str) or not job_id:
        return None
    return job_state.job_path(runtime_root, job_id)


def _record_reopen(
    job: dict[str, Any],
    torrent: dict[str, Any] | None,
    torrent_hash: str,
    errors: list[str],
) -> None:
    """Append the dated re-open record to the new job's history."""
    path = _job_history_path(job)
    if path is None or not path.is_file():
        return
    name = job.get("qbit_name")
    if not isinstance(name, str) or not name:
        name = torrent.get("name") if torrent is not None else None
    detail = f"[{date.today().isoformat()}] re-open: Done row received new hash {torrent_hash[:12]}"
    if isinstance(name, str) and name:
        detail += f" ({name})"
    try:
        job_state.append_history(path, task="row_reopened", detail=detail, outcome="ok")
    except Exception as exc:  # history write failure must not undo the status write
        errors.append(f"Job history update failed for {path}: {exc}")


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

        transitioned = False
        if target is not None and target != current:
            write = {
                "job_id": rep_job.get("job_id"),
                "notion_page_id": page_id,
                "from": current,
                "to": target,
            }
            evidence_entries = (
                new_entries if current == DONE and new_entries is not None else entries
            )
            if target == BLOCKED and _missing_torrent(evidence_entries):
                write["reason"] = MISSING_TORRENT_REASON
            result.planned.append(write)
            if not dry_run:
                try:
                    notion_client.update_page_properties(page_id, {"Status": select(target)})
                except Exception as exc:  # one failed PATCH must not stop remaining writes
                    result.errors.append(f"Notion update failed for page {page_id}: {exc}")
                    continue
                result.applied.append(write)
                transitioned = True
        else:
            reason = "terminal" if current in _TERMINAL else "no_transition"
            result.skipped.append({**checked, "reason": reason})

        if dry_run:
            continue

        names = [
            name for job, _ in entries if isinstance((name := job.get("qbit_name")), str) and name
        ]
        _ensure_torrent_name(notion_client, page_id, names, result.errors)

        if transitioned and current == DONE and new_entries:
            for job, torrent in new_entries:
                torrent_hash = job.get("qbit_hash")
                if isinstance(torrent_hash, str):
                    _record_reopen(job, torrent, torrent_hash, result.errors)

    return result
