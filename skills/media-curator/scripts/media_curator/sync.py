"""Deterministic Notion status synchronization.

Plans and applies the safe subset of status transitions derived from a
:class:`~media_curator.status.StatusReport` snapshot. Rows are joined only on
stored identifiers (``campaign.notion_page_id`` / ``campaign.qbit_hash``);
names are never used for matching, and a campaign whose row cannot be matched
is never written.

Transitions are evaluated in this order, first match wins:

1. qBittorrent complete, Notion ``待下載``/``下載中``/``阻塞`` -> ``下載完成``.
2. campaign ``stage == "stage"``, Notion ``下載完成`` -> ``待字幕``.
3. campaign ``stage == "done"`` and ``verify_status == "passed"``, Notion not
   ``完成`` -> ``完成``.
4. qBittorrent ``error``/``missingFiles``, Notion not ``完成`` -> ``阻塞``.

``完成`` is terminal and is never overwritten; ``阻塞`` is not, so a torrent that
finishes later recovers to ``下載完成``. A ``broken`` torrent never triggers
``阻塞``. Mismatches reported by :mod:`media_curator.status` are carried through
for review but never written.

Re-checks use the same in-memory snapshot, so an edit made in Notion between
the snapshot and the PATCH is not detected. That accepted TOCTOU window is why
only these narrow, monotonic transitions are automated.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from media_curator.services.notion import NotionClient, select
from media_curator.status import StatusReport

PENDING_DOWNLOAD = "待下載"
DOWNLOADING = "下載中"
DOWNLOADED = "下載完成"
WAITING_SUBTITLES = "待字幕"
BLOCKED = "阻塞"
DONE = "完成"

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


def _target_status(
    campaign: dict[str, Any],
    row: dict[str, Any],
    torrent: dict[str, Any] | None,
) -> str | None:
    """Return the next status for one matched row, or ``None`` when unsafe."""
    current = row.get("status")
    if current in _TERMINAL:
        return None
    if torrent is not None and torrent.get("complete") and current in _REDOWNLOADABLE:
        return DOWNLOADED
    if campaign.get("stage") == "stage" and current == DOWNLOADED:
        return WAITING_SUBTITLES
    if (
        campaign.get("stage") == "done"
        and campaign.get("verify_status") == "passed"
        and current != DONE
    ):
        return DONE
    if torrent is not None and torrent.get("state") in _BLOCKING_STATES:
        return BLOCKED
    return None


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

    for campaign in report.campaigns:
        campaign_id = campaign.get("campaign_id")
        page_id = campaign.get("notion_page_id")
        torrent_hash = campaign.get("qbit_hash")
        row = notion_by_id.get(page_id) if isinstance(page_id, str) else None
        torrent = torrent_by_hash.get(torrent_hash) if isinstance(torrent_hash, str) else None
        current = row.get("status") if row is not None else None
        target = _target_status(campaign, row, torrent) if row is not None else None

        checked = {
            "campaign_id": campaign_id,
            "notion_page_id": page_id,
            "qbit_hash": torrent_hash,
            "stage": campaign.get("stage"),
            "current": current,
            "target": target,
        }
        result.checked.append(checked)

        if row is None or not isinstance(page_id, str):
            result.skipped.append({**checked, "reason": "unmatched_notion"})
            continue
        if target is None or target == current:
            reason = "terminal" if current in _TERMINAL else "no_transition"
            result.skipped.append({**checked, "reason": reason})
            continue

        write = {
            "campaign_id": campaign_id,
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

    return result
