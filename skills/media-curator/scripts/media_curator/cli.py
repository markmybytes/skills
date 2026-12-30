"""Command-line interface for media-curator."""

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from media_curator import __version__, config, job, preflight
from media_curator import init as init_mod
from media_curator.classification import classify_extension
from media_curator.core.media import is_video
from media_curator.features.diff import diff_trees
from media_curator.features.inspect import InspectError, frames, probe
from media_curator.features.nfo.api import generate_mapped_episode_nfos
from media_curator.features.organize.mapped import organize_mapped_series
from media_curator.features.organize.movie import folder_name_error, organize_movie
from media_curator.features.replace import (
    MERGE_COLLISION_PREVIEW,
    PURE_ADD_NOTE,
    inspect_deploy_state,
    merge_candidate,
    promote_candidate,
    replace_candidate,
)
from media_curator.features.split import SplitPlanError, load_split_plan, split_staging
from media_curator.features.staging import stage_copy
from media_curator.features.subtitles.mapped import place_staged_subtitles
from media_curator.features.subtitles.movie import place_movie_subtitles
from media_curator.features.subtitles.resolve import apply_subtitle_renames
from media_curator.mapping import MappingError, load
from media_curator.services.notion import (
    NotionClient,
    NotionConfig,
    NotionError,
    number,
    select,
)
from media_curator.services.qbittorrent import (
    QBitClient,
    QBitConfig,
    QBitError,
    selected_summary,
)
from media_curator.status import NOTION_READ_PROPERTIES, collect_status, normalize_notion_page
from media_curator.sync import sync_status
from media_curator.verification import verify_mapped_library

type CLIArgs = Sequence[str] | None
type Handler = Callable[[argparse.Namespace], int]

NOTION_STATUS_CHOICES = ("Downloading", "Organizing", "Verifying", "Blocked")
JOB_SUFFIX_PATTERN = re.compile(r"^[a-z0-9]{1,8}(-[a-z0-9]{1,8})*$")
JOB_SUFFIX_MAX_LENGTH = 16


def _add_preflight_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--runtime-root", type=_normalized_path, help="Runtime data root directory (optional)"
    )
    parser.add_argument(
        "--live", action="store_true", help="Run live Notion and qBittorrent pings (optional)"
    )


def _add_status_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--job", type=Path, help="Job JSON file (optional)")
    parser.add_argument(
        "--runtime-root", type=_normalized_path, help="Runtime data root directory (optional)"
    )
    parser.add_argument("--stage", help="Filter jobs by stage (optional)")
    parser.add_argument("--notion-status", help="Filter Notion rows by 狀態 value (optional)")
    parser.add_argument("--qbit-state", help="Filter torrents by qBittorrent state (optional)")
    parser.add_argument(
        "--source",
        choices=("all", "notion", "qbittorrent", "job"),
        default="all",
        help="Sources to query: all, notion, qbittorrent, or job (default: all, optional)",
    )


def _add_task_sync_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--job", type=Path, help="Job JSON file (optional)")
    parser.add_argument(
        "--runtime-root", type=_normalized_path, help="Runtime data root directory (optional)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_inventory_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("path", type=Path, help="Directory to inventory (required)")


def _add_qbit_list_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--hash",
        action="append",
        default=[],
        help="Torrent info hash to match, repeatable (optional)",
    )
    parser.add_argument("--complete", action="store_true", help="Only complete torrents (optional)")


def _add_qbit_export_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("hash", help="Torrent info hash (required)")
    parser.add_argument("destination", type=Path, help="Output .torrent file path (required)")
    parser.add_argument(
        "--archive-dir",
        type=Path,
        help="Also archive identical bytes to <dir>/<hash12>.torrent (optional)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError(f"must be a positive integer: {value}")
    return parsed


def _job_suffix(value: str) -> str:
    if len(value) > JOB_SUFFIX_MAX_LENGTH or not JOB_SUFFIX_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError(
            "job suffix must be lowercase letters/digits separated by hyphens, max 16 characters"
        )
    return value


def _frame_positions(value: str) -> list[float]:
    """Parse comma-separated percentages into 0-1 frame positions."""
    try:
        numbers = [float(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid frame positions: {value}") from exc
    if not numbers or any(not 0 < percent <= 100 for percent in numbers):
        raise argparse.ArgumentTypeError(f"frame percentages must be positive and <= 100: {value}")
    return [percent / 100.0 for percent in numbers]


def _non_empty(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("must not be empty")
    return value


def _normalized_path(value: str) -> Path:
    return Path(config.normalize_path(value))


def _parse_library_root(value: str) -> tuple[str, str]:
    key, separator, raw_path = value.partition("=")
    key = key.strip()
    path = config.normalize_path(raw_path.strip())
    if not separator or not key or not path:
        raise argparse.ArgumentTypeError(f"expected KEY=VALUE, got {value!r}")
    if (
        path.startswith("/")
        or Path(path).is_absolute()
        or re.match(r"^[A-Za-z]:/", path) is not None
    ):
        raise argparse.ArgumentTypeError(f"library root must be share-relative, got {value!r}")
    return key, path


def _group_library_roots(items: Sequence[tuple[str, str]]) -> dict[str, list[str]]:
    """Group repeated KEY=VALUE entries into ordered paths per key."""
    grouped: dict[str, list[str]] = {}
    for key, path in items:
        grouped.setdefault(key, []).append(path)
    return grouped


def _add_init_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--runtime-root",
        type=_normalized_path,
        help=(
            "Runtime data root directory (optional; defaults to config.json runtime_root; "
            "recommended: the library root, holding .media-curator/)"
        ),
    )
    parser.add_argument(
        "--library-root",
        action="append",
        default=[],
        type=_parse_library_root,
        metavar="KEY=VALUE",
        help="Share-relative library root as Destination=path, repeatable (optional)",
    )
    parser.add_argument(
        "--live", action="store_true", help="Run live Notion and qBittorrent pings (optional)"
    )
    parser.add_argument(
        "--qbit-mount",
        type=_normalized_path,
        help="This host's mount path of the qBittorrent download root (optional)",
    )


def _add_notion_list_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--status", help="Filter rows by 狀態 value (optional)")
    parser.add_argument(
        "--destination", type=_non_empty, help="Filter rows by Destination value (optional)"
    )
    parser.add_argument(
        "--limit",
        type=_positive_int,
        default=None,
        help="Maximum rows to return (default: all, optional)",
    )


def _add_context_init_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--file", type=_normalized_path, required=True, help="CONTEXT.md file path (required)"
    )
    parser.add_argument(
        "--library-root",
        action="append",
        default=[],
        type=_parse_library_root,
        metavar="KEY=VALUE",
        help="Share-relative library root as Destination=path, repeatable (optional)",
    )
    parser.add_argument(
        "--note",
        action="append",
        default=[],
        help="Dated note line to append, repeatable (optional)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the planned content without writing (optional)",
    )


def _add_context_set_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("key", help="Environment key to rewrite (required)")
    parser.add_argument("value", help="New value for the key (required)")
    parser.add_argument(
        "--file",
        type=_normalized_path,
        help="CONTEXT.md file path (optional; defaults under config.json runtime_root)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the planned change without writing (optional)"
    )


def _add_notion_set_status_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("page_id", help="Notion page id (required)")
    parser.add_argument("status", choices=NOTION_STATUS_CHOICES, help="New 狀態 value (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_notion_row_create_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--title", required=True, help="Row title (required)")
    parser.add_argument(
        "--destination", type=_non_empty, required=True, help="Destination select value (required)"
    )
    parser.add_argument("--season", type=int, help="Season number (optional)")
    parser.add_argument("--year", type=int, help="Release year (optional)")
    parser.add_argument("--tmdb-id", type=int, help="TMDB id (optional)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_qbit_files_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("hash", help="Torrent info hash (required)")


def _add_diff_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("a_root", type=Path, help="First directory tree (required)")
    parser.add_argument("b_root", type=Path, help="Second directory tree (required)")


def _add_probe_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", type=Path, help="Media file to probe (required)")


def _add_frames_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", type=Path, help="Video file to extract frames from (required)")
    parser.add_argument(
        "--at",
        type=_frame_positions,
        default=_frame_positions("25,50,75"),
        help="Comma-separated frame percentages, 1-100 (default: 25,50,75, optional)",
    )
    parser.add_argument(
        "--out", type=Path, help="JPEG output directory (optional; defaults to a temp dir)"
    )
    parser.add_argument(
        "--runtime", type=float, help="Runtime in seconds to override probe (optional)"
    )


def _add_finalize_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--candidate-root", type=Path, required=True, help="Candidate directory (required)"
    )
    parser.add_argument(
        "--destination-root", type=Path, required=True, help="Library destination (required)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the state without writing (optional)"
    )


def _add_stage_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--source-path",
        type=Path,
        required=True,
        help="CLI-readable source path to stage from (required)",
    )
    parser.add_argument(
        "--staging-root", type=Path, required=True, help="Media-side staging root (required)"
    )
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_bind_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--notion-page", required=True, help="Notion page id (required)")
    parser.add_argument("--qbit-hash", required=True, help="qBittorrent info hash (required)")
    parser.add_argument(
        "--runtime-root",
        type=_normalized_path,
        required=True,
        help="Runtime data root directory (required)",
    )
    parser.add_argument(
        "--staging-root",
        type=Path,
        help="Media-side staging root (optional; derives under the runtime root)",
    )
    parser.add_argument(
        "--library-root", type=Path, required=True, help="Library parent directory (required)"
    )
    parser.add_argument("--qbit-name", help="Torrent name (optional)")
    parser.add_argument("--source-path", help="CLI-readable source path for staging (optional)")
    parser.add_argument("--tmdb-id", type=int, help="TMDB id (optional)")
    parser.add_argument(
        "--job-suffix",
        type=_job_suffix,
        help="Job id suffix, lowercase letters/digits with hyphens, max 16 chars (optional)",
    )
    parser.add_argument(
        "--job", type=Path, help="Job JSON file (optional; defaults under the runtime root)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_split_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("staging_root", type=Path, help="Staging root to split (required)")
    parser.add_argument("--plan", type=Path, required=True, help="Split plan JSON file (required)")
    parser.add_argument(
        "--copy", action="store_true", help="Copy files instead of moving them (optional)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_subtitles_resolve_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "staging_root", type=Path, help="Staging root holding the subtitles (required)"
    )
    parser.add_argument("--plan", type=Path, required=True, help="Rename plan JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_subtitles_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "staging_root", type=Path, help="Staging root with subtitle sidecars (required)"
    )
    parser.add_argument(
        "candidate_root", type=Path, help="Organized candidate directory (required)"
    )
    parser.add_argument(
        "--mapping", type=Path, required=True, help="Episode map JSON file (required)"
    )
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_organize_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("staging_root", type=Path, help="Staging root to organize (required)")
    parser.add_argument(
        "organize_root", type=Path, help="Series output parent directory (required)"
    )
    parser.add_argument(
        "--mapping", type=Path, required=True, help="Episode map JSON file (required)"
    )
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )
    parser.add_argument(
        "--force-nfo", action="store_true", help="Regenerate existing NFO files (optional)"
    )
    parser.add_argument("--no-nfo", action="store_true", help="Skip NFO generation (optional)")
    parser.add_argument(
        "--transfer",
        choices=("move", "copy"),
        default="move",
        help="Transfer mode: move or copy (default: move, optional)",
    )


def _add_organize_movie_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("staging_root", type=Path, help="Staging root to organize (required)")
    parser.add_argument(
        "candidate_root",
        type=Path,
        help="Movie organize output root (the folder is created inside it) (required)",
    )
    parser.add_argument("--folder-name", required=True, help="Movie folder name (required)")
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--main-video",
        default=None,
        help="exact filename of the main video; required when the staging "
        "tree holds several videos, ignored with a single video (optional)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_subtitles_movie_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "staging_root", type=Path, help="Staging root with subtitle sidecars (required)"
    )
    parser.add_argument("candidate_root", type=Path, help="Movie candidate folder (required)")
    parser.add_argument("--folder-name", required=True, help="Movie folder name (required)")
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_nfo_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("candidate_root", type=Path, help="Candidate directory (required)")
    parser.add_argument(
        "--mapping", type=Path, required=True, help="Episode map JSON file (required)"
    )
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )
    parser.add_argument(
        "--force", action="store_true", help="Overwrite existing NFO files (optional)"
    )


def _add_verify_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("candidate_root", type=Path, help="Candidate directory (required)")
    parser.add_argument(
        "--mapping", type=Path, required=True, help="Episode map JSON file (required)"
    )
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")


def _add_verify_movie_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "candidate_root",
        type=Path,
        help="Movie candidate folder (the organized item directory) (required)",
    )
    parser.add_argument("--folder-name", required=True, help="Movie folder name (required)")
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")


def _add_promote_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--candidate-root", type=Path, required=True, help="Candidate directory (required)"
    )
    parser.add_argument(
        "--destination-root", type=Path, required=True, help="Library destination (required)"
    )
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_replace_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--candidate-root", type=Path, required=True, help="Candidate directory (required)"
    )
    parser.add_argument(
        "--target-root", type=Path, required=True, help="Existing show directory (required)"
    )
    parser.add_argument(
        "--scope", choices=("series", "season"), required=True, help="Replacement scope (required)"
    )
    parser.add_argument("--season", type=int, help="Season number for season scope (optional)")
    parser.add_argument(
        "--delete",
        action="store_true",
        help="--delete deletes nothing; target-unique files are moved into the backup (optional)",
    )
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _add_merge_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--candidate-root", type=Path, required=True, help="Candidate item directory (required)"
    )
    parser.add_argument(
        "--target-root", type=Path, required=True, help="Existing show directory (required)"
    )
    parser.add_argument("--season", type=int, required=True, help="Season number (required)")
    parser.add_argument("--job", type=Path, required=True, help="Job JSON file (required)")
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without writing (optional)"
    )


def _leaf(
    subparsers: Any,
    name: str,
    help_text: str,
    add_arguments: Callable[[argparse.ArgumentParser], None],
    handler: Handler,
) -> argparse.ArgumentParser:
    parser: argparse.ArgumentParser = subparsers.add_parser(
        name, help=help_text, description=help_text, allow_abbrev=False
    )
    add_arguments(parser)
    parser.set_defaults(handler=handler)
    return parser


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(
        prog="media-curator",
        description="Deterministic media organization worker",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version", action="version", version=__version__, help="Show the version and exit"
    )
    subparsers = parser.add_subparsers(dest="command")

    _leaf(
        subparsers,
        "preflight",
        "Check this host's runtime data root setup (read-only)",
        _add_preflight_args,
        _run_preflight,
    )
    _leaf(subparsers, "status", "Show job and source status", _add_status_args, _run_status)
    _leaf(
        subparsers,
        "init",
        "Set up and verify the workspace environment",
        _add_init_args,
        _run_init,
    )
    context = subparsers.add_parser(
        "context",
        help="Initialize or fill CONTEXT.md",
        description="Initialize or fill CONTEXT.md",
        allow_abbrev=False,
    )
    context_sub = context.add_subparsers(dest="action", required=True)
    _leaf(
        context_sub,
        "init",
        "Fill a missing or template CONTEXT.md",
        _add_context_init_args,
        _run_context_init,
    )
    _leaf(
        context_sub,
        "set",
        "Rewrite one Environment line and note the change",
        _add_context_set_args,
        _run_context_set,
    )
    _leaf(
        subparsers,
        "inventory",
        "List files and detected roles",
        _add_inventory_args,
        _run_inventory,
    )
    _leaf(subparsers, "diff", "Diff two directory trees as JSON", _add_diff_args, _run_diff)
    _leaf(subparsers, "probe", "Probe a media file", _add_probe_args, _run_probe)
    _leaf(subparsers, "frames", "Extract JPEG frames from a video", _add_frames_args, _run_frames)

    qbittorrent = subparsers.add_parser(
        "qbittorrent",
        help="qBittorrent source commands",
        description="qBittorrent source commands",
        allow_abbrev=False,
    )
    qbit_sub = qbittorrent.add_subparsers(dest="action", required=True)
    _leaf(qbit_sub, "list", "List torrents as JSON", _add_qbit_list_args, _run_qbit_list)
    _leaf(qbit_sub, "export", "Export a .torrent file", _add_qbit_export_args, _run_qbit_export)
    _leaf(
        qbit_sub, "files", "List a torrent's files as JSON", _add_qbit_files_args, _run_qbit_files
    )

    notion = subparsers.add_parser(
        "notion",
        help="Notion source commands",
        description="Notion source commands",
        allow_abbrev=False,
    )
    notion_sub = notion.add_subparsers(dest="action", required=True)
    _leaf(notion_sub, "list", "List Notion rows as JSON", _add_notion_list_args, _run_notion_list)
    _leaf(
        notion_sub,
        "set-status",
        "Set the 狀態 select property",
        _add_notion_set_status_args,
        _run_notion_set_status,
    )
    _leaf(
        notion_sub,
        "row-create",
        "Create a row in the data source (Status defaults to Todo)",
        _add_notion_row_create_args,
        _run_notion_row_create,
    )

    task = subparsers.add_parser(
        "task", help="Curation task steps", description="Curation task steps", allow_abbrev=False
    )
    task_sub = task.add_subparsers(dest="action", required=True)
    _leaf(task_sub, "sync", "Sync Notion status from jobs", _add_task_sync_args, _run_task_sync)
    _leaf(task_sub, "stage", "Copy qBit content to media staging", _add_stage_args, _run_stage)
    _leaf(task_sub, "bind", "Bind a job to its sources and roots", _add_bind_args, _run_bind)
    _leaf(task_sub, "nfo", "Generate NFO files from an episode map", _add_nfo_args, _run_nfo)
    _leaf(
        task_sub,
        "split",
        "Split a multi-item staging root into per-item directories",
        _add_split_args,
        _run_split,
    )

    organize = task_sub.add_parser(
        "organize",
        help="Place a release into a library",
        description="Place a release into a library",
        allow_abbrev=False,
    )
    organize_sub = organize.add_subparsers(dest="kind", required=True)
    _leaf(organize_sub, "series", "Place mapped episodes", _add_organize_args, _run_organize)
    _leaf(
        organize_sub,
        "movie",
        "Place one movie release",
        _add_organize_movie_args,
        _run_organize_movie,
    )

    subtitles = task_sub.add_parser(
        "subtitles",
        help="Place staged subtitle sidecars",
        description="Place staged subtitle sidecars",
        allow_abbrev=False,
    )
    subtitles_sub = subtitles.add_subparsers(dest="kind", required=True)
    _leaf(
        subtitles_sub,
        "series",
        "Place staged subtitle sidecars",
        _add_subtitles_args,
        _run_subtitles,
    )
    _leaf(
        subtitles_sub,
        "movie",
        "Place staged movie subtitle sidecars",
        _add_subtitles_movie_args,
        _run_subtitles_movie,
    )
    _leaf(
        subtitles_sub,
        "resolve",
        "Apply a subtitle rename plan under staging",
        _add_subtitles_resolve_args,
        _run_subtitles_resolve,
    )

    verify = task_sub.add_parser(
        "verify",
        help="Verify library contents",
        description="Verify library contents",
        allow_abbrev=False,
    )
    verify_sub = verify.add_subparsers(dest="kind", required=True)
    _leaf(
        verify_sub, "series", "Verify mapped paths and NFO contents", _add_verify_args, _run_verify
    )
    _leaf(
        verify_sub, "movie", "Verify one organized movie", _add_verify_movie_args, _run_verify_movie
    )

    deploy = task_sub.add_parser(
        "deploy", help="Publish a candidate", description="Publish a candidate", allow_abbrev=False
    )
    deploy_sub = deploy.add_subparsers(dest="kind", required=True)
    _leaf(deploy_sub, "new", "Move a new candidate into a library", _add_promote_args, _run_promote)
    _leaf(
        deploy_sub, "replace", "Replace an existing show or season", _add_replace_args, _run_replace
    )
    _leaf(
        deploy_sub,
        "merge",
        "Merge missing season files into an existing show",
        _add_merge_args,
        _run_merge,
    )
    _leaf(
        deploy_sub,
        "finalize",
        "Finalize a completed deploy",
        _add_finalize_args,
        _run_deploy_finalize,
    )

    return parser


def _load_dotenv_file(path: Path) -> None:
    """Apply one dotenv file without overriding already-set keys."""
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, separator, value = line.partition("=")
        if not separator:
            continue
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def _load_share_env(runtime_root: str | None) -> None:
    """Load <runtime_root>/.media-curator/.env without overriding real env."""
    if not runtime_root:
        return
    root = Path(runtime_root)
    if not root.is_dir():
        return
    _load_dotenv_file(root / ".media-curator" / ".env")


def _emit(value: dict[str, Any]) -> None:
    payload: dict[str, Any] = {
        **value,
        "errors": list(value.get("errors") or []),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _path_list(paths: Sequence[Path]) -> list[str]:
    return [str(path) for path in paths]


def _env_value(name: str) -> str | None:
    return os.environ.get(name) or None


def _qbit_config_from_env() -> QBitConfig:
    """Build qBittorrent config from the environment, blank values read as unset."""
    base_url = os.environ.get("MC_QBIT_URL")
    if not base_url:
        raise ValueError("MC_QBIT_URL is required")
    return QBitConfig(
        base_url=base_url,
        app_auth=os.environ.get("MC_QBIT_AUTH") or "auto",
        api_key=_env_value("MC_QBIT_API_KEY"),
        username=_env_value("MC_QBIT_USER"),
        password=_env_value("MC_QBIT_PASSWORD"),
        proxy_user=_env_value("MC_QBIT_PROXY_USER"),
        proxy_password=_env_value("MC_QBIT_PROXY_PASSWORD"),
    )


def _qbit_client() -> QBitClient:
    return QBitClient(_qbit_config_from_env())


def _notion_client() -> NotionClient:
    token = os.environ.get("MC_NOTION_TOKEN")
    if not token:
        raise ValueError("MC_NOTION_TOKEN is required")
    return NotionClient(NotionConfig(token=token))


def _notion_data_source_id() -> str:
    value = os.environ.get("MC_NOTION_DATA_SOURCE_ID")
    if not value:
        raise ValueError("MC_NOTION_DATA_SOURCE_ID is required")
    return value


def _run_qbit_list(args: argparse.Namespace) -> int:
    torrents = _qbit_client().torrents(args.hash or None)
    if args.complete:
        torrents = [torrent for torrent in torrents if torrent.is_complete]
    _emit(
        {
            "torrents": [
                {
                    "hash": torrent.hash,
                    "name": torrent.name,
                    "state": torrent.state,
                    "progress": torrent.progress,
                    "completion_on": torrent.completion_on,
                    "content_path": torrent.content_path,
                    "save_path": torrent.save_path,
                    "size": torrent.size,
                    "complete": torrent.is_complete,
                }
                for torrent in torrents
            ]
        }
    )
    return 0


def _run_qbit_export(args: argparse.Namespace) -> int:
    archive_path: Path | None = None
    if args.archive_dir is not None:
        archive_path = args.archive_dir / f"{args.hash[:12]}.torrent"
    if args.dry_run:
        planned: dict[str, Any] = {"exported": str(args.destination)}
        if archive_path is not None:
            planned["archived"] = str(archive_path)
        _emit({"dry_run": True, "hash": args.hash, "planned": planned})
        return 0
    _qbit_client().export_torrent(args.hash, args.destination)
    payload: dict[str, Any] = {"exported": str(args.destination), "hash": args.hash}
    if archive_path is not None:
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        archive_path.write_bytes(args.destination.read_bytes())
        payload["archived"] = str(archive_path)
    _emit(payload)
    return 0


def _run_qbit_files(args: argparse.Namespace) -> int:
    files = _qbit_client().torrent_files(args.hash)
    _emit({"hash": args.hash, "files": files, "summary": selected_summary(files)})
    return 0


def _notion_filter(args: argparse.Namespace) -> dict[str, Any] | None:
    property_name = args.destination
    conditions: list[dict[str, Any]] = []
    if args.status:
        conditions.append({"property": "狀態", "select": {"equals": args.status}})
    if property_name:
        conditions.append({"property": "Destination", "select": {"equals": property_name}})
    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"and": conditions}


def _run_notion_list(args: argparse.Namespace) -> int:
    client = _notion_client()
    data_source_id = _notion_data_source_id()
    filter_value = _notion_filter(args)
    limit: int | None = args.limit
    rows: list[dict[str, Any]] = []
    cursor: str | None = None
    limited = False
    while True:
        page_size = 100 if limit is None else max(1, min(limit - len(rows), 100))
        response = client.query_data_source(
            data_source_id,
            filter_value=filter_value,
            start_cursor=cursor,
            page_size=page_size,
            property_names=list(NOTION_READ_PROPERTIES),
        )
        results = response.get("results", [])
        rows.extend(normalize_notion_page(page) for page in results if isinstance(page, dict))
        has_more = bool(response.get("has_more"))
        cursor = response.get("next_cursor")
        if limit is not None and len(rows) >= limit:
            if len(rows) > limit or has_more:
                limited = True
            rows = rows[:limit]
            break
        if not has_more or not cursor:
            break
    _emit({"rows": rows, "limited": limited})
    return 0


def _run_notion_set_status(args: argparse.Namespace) -> int:
    properties = {"狀態": select(args.status)}
    if args.dry_run:
        _emit({"dry_run": True, "page_id": args.page_id, "planned": {"properties": properties}})
        return 0
    page = _notion_client().update_page_properties(args.page_id, properties)
    _emit({"page_id": args.page_id, "status": args.status, "updated": page.get("id")})
    return 0


def _run_notion_row_create(args: argparse.Namespace) -> int:
    properties: dict[str, Any] = {
        "名稱": {"title": [{"text": {"content": args.title}}]},
        "Destination": select(args.destination),
        "狀態": select("Todo"),
    }
    if args.season is not None:
        properties["季度"] = number(args.season)
    if args.year is not None:
        properties["發佈年份"] = number(args.year)
    if args.tmdb_id is not None:
        properties["TMDB ID"] = number(args.tmdb_id)
    if args.dry_run:
        _emit({"dry_run": True, "planned": {"properties": properties}})
        return 0
    client = _notion_client()
    data_source_id = _notion_data_source_id()
    page = client.create_page(data_source_id, properties)
    _emit({"page_id": page.get("id"), "url": page.get("url")})
    return 0


def _run_diff(args: argparse.Namespace) -> int:
    for root in (args.a_root, args.b_root):
        if not root.is_dir():
            raise NotADirectoryError(root)
    _emit(diff_trees(args.a_root, args.b_root))
    return 0


def _run_probe(args: argparse.Namespace) -> int:
    _emit(probe(args.file))
    return 0


def _run_frames(args: argparse.Namespace) -> int:
    path: Path = args.file
    out_dir: Path = (
        args.out
        if args.out is not None
        else Path(tempfile.gettempdir()) / "media-curator-frames" / path.stem
    )
    runtime: float | None = args.runtime
    if runtime is None:
        info = probe(path)
        runtime_value = info.get("runtime_seconds")
        runtime = runtime_value if isinstance(runtime_value, float) else None
    outputs = frames(path, args.at, out_dir, runtime_seconds=runtime)
    _emit({"frames": _path_list(outputs)})
    return 0


def _runtime_root(args: argparse.Namespace) -> Path | None:
    root, _source = config.runtime_root_from(args.runtime_root)
    return Path(root) if root is not None else None


def _require_job(path: Path) -> dict[str, Any]:
    """Load, validate and host-guard a required job before the operation runs."""
    return job.guard_host(path)


def _stage_at_least(current: str, target: str) -> str:
    """Return the later of two stages, so a job update never regresses."""
    return target if job.STAGE_RANKS[target] > job.STAGE_RANKS[current] else current


def _require_verified(state: dict[str, Any]) -> None:
    """Refuse deployment until verification passed."""
    if state.get("verify_status") != "passed":
        found = state.get("verify_status")
        raise ValueError(f"Job verify_status must be 'passed' before deploy, found {found!r}")


def _emit_job(payload: dict[str, Any], job_path: Path | None) -> None:
    """Emit a payload, naming the job when one was supplied."""
    if job_path is not None:
        payload["job"] = str(job_path)
    _emit(payload)


def _record_history(job_path: Path, task: str, detail: str) -> None:
    """Append an ok history entry and stamp the host on the job."""
    job.append_history(job_path, task=task, detail=detail, outcome="ok")
    job.stamp_host(job_path)


def _run_context_init(args: argparse.Namespace) -> int:
    """Fill, append notes to, or refuse CONTEXT.md through ``context init``."""
    result = init_mod.fill_context_file(
        args.file, args.library_root, args.note, dry_run=args.dry_run
    )
    if args.dry_run:
        result["planned"] = {"file": result["file"], "content": result["content"]}
    _emit(result)
    return 0


def _default_context_file() -> Path:
    root, _source = config.runtime_root_from(None)
    if root is None:
        raise ValueError("context set needs --file when runtime_root is not set in config.json")
    return Path(root) / ".media-curator" / "CONTEXT.md"


def _run_context_set(args: argparse.Namespace) -> int:
    """Rewrite one Environment line in CONTEXT.md and append a dated note."""
    target = args.file if args.file is not None else _default_context_file()
    result = init_mod.set_context_entry(target, args.key, args.value, dry_run=args.dry_run)
    if args.dry_run:
        result["planned"] = {
            "file": result["file"],
            "key": result["key"],
            "old": result["old"],
            "new": result["new"],
            "line": result["line"],
        }
    _emit(result)
    return 0


def _run_status(args: argparse.Namespace) -> int:
    notion_client = None
    data_source_id = None
    qbit_client = None
    source_errors: list[str] = []
    if args.source in ("all", "notion"):
        try:
            notion_client = _notion_client()
            data_source_id = _notion_data_source_id()
        except ValueError as exc:
            notion_client = None
            data_source_id = None
            source_errors.append(str(exc))
    if args.source in ("all", "qbittorrent"):
        try:
            qbit_client = _qbit_client()
        except ValueError as exc:
            source_errors.append(str(exc))

    runtime_root = _runtime_root(args)
    if args.source in ("all", "job") and args.job is None and runtime_root is None:
        source_errors.append(
            "job source requires --job, --runtime-root or runtime_root in config.json"
        )

    status_args: dict[str, Any] = {
        "runtime_root": runtime_root,
        "job_path": args.job,
        "stage": args.stage,
        "notion_status": args.notion_status,
        "qbit_state": args.qbit_state,
        "notion_client": notion_client,
        "qbit_client": qbit_client,
        "include_notion": args.source in ("all", "notion"),
        "include_qbit": args.source in ("all", "qbittorrent"),
        "include_jobs": args.source in ("all", "job"),
    }
    if data_source_id is not None:
        status_args["data_source_id"] = data_source_id
    report = collect_status(**status_args)
    payload = report.to_dict()
    payload["errors"] = [*(payload.get("errors") or []), *source_errors]
    _emit(payload)
    return 1 if payload["errors"] else 0


def _run_preflight(args: argparse.Namespace) -> int:
    payload = preflight.run_preflight(runtime_root_flag=args.runtime_root, live=args.live)
    _emit(payload)
    return 0 if payload["state"] == "ready" else 1


def _run_init(args: argparse.Namespace) -> int:
    notion_client = None
    qbit_client = None
    build_errors: list[str] = []
    if args.live:
        if os.environ.get("MC_NOTION_TOKEN"):
            try:
                notion_client = _notion_client()
            except ValueError as exc:
                notion_client = None
                build_errors.append(f"Notion client not built: {exc}")
        if os.environ.get("MC_QBIT_URL"):
            try:
                qbit_client = _qbit_client()
            except ValueError as exc:
                qbit_client = None
                build_errors.append(f"qBittorrent client not built: {exc}")
    runtime_root, _source = config.runtime_root_from(args.runtime_root)
    if runtime_root is None:
        raise ValueError(
            "runtime_root is not set: pass --runtime-root <path> or set runtime_root in config.json"
        )
    report = init_mod.run_init(
        Path(runtime_root),
        _group_library_roots(args.library_root),
        live=args.live,
        notion_client=notion_client,
        qbit_client=qbit_client,
        qbit_mount=args.qbit_mount,
    )
    report.errors.extend(build_errors)
    _emit(report.to_dict())
    return 1 if report.errors else 0


def _sync_job_paths(job_path: Path | None, runtime_root: Path | None) -> list[Path]:
    if job_path is not None:
        return [job_path] if job_path.is_file() else []
    if runtime_root is None:
        return []
    directory = job.jobs_dir(runtime_root)
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.glob("*.json") if path.is_file())


def _run_task_sync(args: argparse.Namespace) -> int:
    source_errors = [
        f"{name} is required"
        for name in (
            "MC_NOTION_TOKEN",
            "MC_NOTION_DATA_SOURCE_ID",
            "MC_QBIT_URL",
        )
        if not os.environ.get(name)
    ]
    runtime_root = _runtime_root(args)
    if args.job is None and runtime_root is None:
        source_errors.append(
            "job source requires --job, --runtime-root or runtime_root in config.json"
        )
    if source_errors:
        _emit({"errors": source_errors})
        return 1

    job_paths = _sync_job_paths(args.job, runtime_root)
    for path in job_paths:
        try:
            job.guard_host(path)
        except ValueError as exc:
            if "was last mutated" in str(exc):
                _emit({"errors": [str(exc)]})
                return 1

    notion_client = _notion_client()
    data_source_id = _notion_data_source_id()
    qbit_client = _qbit_client()
    report = collect_status(
        runtime_root=runtime_root,
        job_path=args.job,
        notion_client=notion_client,
        qbit_client=qbit_client,
        data_source_id=data_source_id,
    )
    if report.errors:
        _emit(report.to_dict())
        return 1

    result = sync_status(report, notion_client, dry_run=args.dry_run)
    if not args.dry_run:
        for path in job_paths:
            if path.is_file():
                try:
                    job.stamp_host(path)
                except OSError, ValueError:
                    continue
    _emit(result.to_dict())
    return 1 if result.errors else 0


def _run_subtitles(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    _require_job(job_path)
    episode_map = load(args.mapping)
    result = place_staged_subtitles(
        args.staging_root,
        args.candidate_root,
        episode_map,
        dry_run=args.dry_run,
    )
    payload: dict[str, Any] = {
        "placed": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.placed
        ],
        "skipped": _path_list(result.skipped),
        "unpaired": _path_list(result.unpaired),
        "subtitle_collisions": _collision_payload(result.subtitle_collisions),
        "subtitle_locale_notes": _locale_note_payload(result.subtitle_locale_notes),
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    if result.errors or result.unpaired:
        return 1
    if not args.dry_run:
        job.update(
            job_path,
            subtitle_status="complete",
            episode_map_path=str(args.mapping.resolve()),
        )
        _record_history(job_path, "subtitles", f"{args.staging_root} -> {args.candidate_root}")
    return 0


def _run_split(args: argparse.Namespace) -> int:
    try:
        plan = load_split_plan(args.plan)
    except SplitPlanError as exc:
        _emit({"errors": [str(exc)]})
        return 1
    result = split_staging(
        args.staging_root,
        plan,
        dry_run=args.dry_run,
        copy=args.copy,
    )
    _emit(result.to_dict())
    return 1 if result.errors else 0


def _run_subtitles_resolve(args: argparse.Namespace) -> int:
    try:
        value: object = json.loads(args.plan.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        _emit({"errors": [f"cannot read rename plan {args.plan}: {exc}"]})
        return 1
    renames = value.get("renames") if isinstance(value, dict) else None
    if not isinstance(renames, list):
        _emit({"errors": ["rename plan must be an object with a renames array"]})
        return 1
    result = apply_subtitle_renames(args.staging_root, renames, dry_run=args.dry_run)
    _emit(result)
    return 1 if result["errors"] else 0


def _run_subtitles_movie(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    _require_job(job_path)
    result = place_movie_subtitles(
        args.staging_root,
        args.candidate_root,
        args.folder_name,
        dry_run=args.dry_run,
    )
    payload: dict[str, Any] = {
        "placed": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.placed
        ],
        "skipped": _path_list(result.skipped),
        "unpaired": _path_list(result.unpaired),
        "subtitle_collisions": _collision_payload(result.subtitle_collisions),
        "subtitle_locale_notes": _locale_note_payload(result.subtitle_locale_notes),
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    if result.errors or result.unpaired:
        return 1
    if not args.dry_run:
        job.update(job_path, subtitle_status="complete")
        _record_history(job_path, "subtitles", f"{args.staging_root} -> {args.candidate_root}")
    return 0


def _run_stage(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    job.ensure_root(state, "staging_root", args.staging_root)
    result = stage_copy(
        args.source_path,
        args.staging_root,
        dry_run=args.dry_run,
        job_path=job_path,
    )
    payload: dict[str, Any] = {
        "placed": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.placed
        ],
        "skipped": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.skipped
        ],
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    if not args.dry_run and not result.errors:
        _record_history(job_path, "stage", f"{args.source_path} -> {args.staging_root}")
    return 1 if result.errors else 0


def _validate_bind_args(args: argparse.Namespace) -> None:
    """Reject wrong-syntax values and missing host paths before any bind write."""
    values = (
        ("--runtime-root", args.runtime_root),
        ("--library-root", args.library_root),
        ("--source-path", args.source_path),
    )
    for flag, value in values:
        if value is not None and "=" in str(value):
            raise ValueError(
                f"{flag} must be a plain path for task bind (got {value!r}); "
                "init uses Destination=path syntax, bind takes plain paths"
            )
    if not str(args.library_root).strip():
        raise ValueError("library_root must not be empty")
    library_root = Path(args.library_root).expanduser()
    if not library_root.is_dir():
        raise ValueError(
            f"--library-root does not exist or is not a directory: {args.library_root}"
        )
    if args.source_path is not None:
        if not str(args.source_path).strip():
            raise ValueError("source_path must not be empty")
        source_path = Path(args.source_path).expanduser()
        if not source_path.exists():
            raise ValueError(f"--source-path does not exist on this host: {args.source_path}")


def _run_bind(args: argparse.Namespace) -> int:
    _validate_bind_args(args)
    job_id = job.job_id_for(args.qbit_hash, args.job_suffix)
    resolved_runtime_root = Path(args.runtime_root).expanduser().resolve()
    job_path: Path | None = args.job
    if job_path is None:
        job_path = job.job_path(resolved_runtime_root, job_id)
    staging_root: Path | None = args.staging_root
    if staging_root is None:
        staging_root = job.staging_dir(resolved_runtime_root, job_id)
    if job_path.exists():
        job.guard_host(job_path)
    fields: dict[str, Any] = {
        "notion_page_id": args.notion_page,
        "qbit_hash": args.qbit_hash,
        "runtime_root": args.runtime_root,
        "staging_root": staging_root,
        "library_root": args.library_root,
        "qbit_name": args.qbit_name,
        "source_path": args.source_path,
        "tmdb_id": args.tmdb_id,
        "job_id": job_id,
    }
    if args.dry_run:
        state = job.merge(job_path, **fields)
    else:
        state = job.bind(job_path, **fields)
        _record_history(job_path, "bind", f"qbit_hash={args.qbit_hash} job_id={job_id}")
    _emit({**state, "job_path": str(job_path), "dry_run": args.dry_run})
    return 0


def _run_promote(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    _require_verified(state)
    result = promote_candidate(args.candidate_root, args.destination_root, dry_run=args.dry_run)
    payload: dict[str, Any] = {
        "destination": str(result.destination),
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    if result.errors:
        return 1
    if not args.dry_run:
        job.update(
            job_path,
            destination_root=str(result.destination),
            stage=_stage_at_least(state["stage"], "done"),
        )
        _record_history(job_path, "deploy_new", f"promoted into {result.destination}")
    return 0


def _run_replace(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    _require_verified(state)
    result = replace_candidate(
        args.candidate_root,
        args.target_root,
        scope=args.scope,
        season=args.season,
        dry_run=args.dry_run,
        delete=args.delete,
    )
    payload: dict[str, Any] = {
        "inherited": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.inherited
        ],
        "backup": str(result.backup) if result.backup is not None else None,
        "destination": str(result.destination),
        "missing_files": _path_list(result.missing_files),
        "notes": result.notes,
        "stays_in_place": _path_list(result.stays_in_place),
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    if result.errors:
        return 1
    if not args.dry_run:
        job.update(
            job_path,
            target_root=str(args.target_root),
            stage=_stage_at_least(state["stage"], "done"),
        )
        pure_add = args.scope == "season" and PURE_ADD_NOTE in result.notes
        task = "deploy_replace_pure_add" if pure_add else "deploy_replace"
        _record_history(job_path, task, f"promoted into {result.destination}")
    return 0


def _run_merge(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    _require_verified(state)
    result = merge_candidate(
        args.candidate_root,
        args.target_root,
        args.season,
        dry_run=args.dry_run,
    )
    payload: dict[str, Any] = {
        "destination": str(result.destination),
        "counts": {
            "move": len(result.moves),
            "skip_same_size": len(result.skipped),
            "collision": len(result.collisions),
        },
        "moves": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.moves
        ],
        "skipped_same_size": _path_list(result.skipped),
        "collision_paths": _path_list(result.collisions[:MERGE_COLLISION_PREVIEW]),
        "notes": result.notes,
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    if result.errors:
        return 1
    if not args.dry_run:
        job.update(
            job_path,
            target_root=str(args.target_root),
            stage=_stage_at_least(state["stage"], "done"),
        )
        _record_history(job_path, "deploy_merge", f"merged into {result.destination}")
    return 0


def _run_deploy_finalize(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    evidence = inspect_deploy_state(args.candidate_root, args.destination_root, job_data=state)
    gate_passed = (
        evidence["state"] in ("promoted", "promoted_pure_add", "promoted_unrecorded")
        and job.STAGE_RANKS[state["stage"]] >= job.STAGE_RANKS["verify"]
        and state.get("verify_status") == "passed"
    )
    payload: dict[str, Any] = {
        **evidence,
        "gate_passed": gate_passed,
        "dry_run": args.dry_run,
    }
    if gate_passed:
        payload["planned"] = {"stage": "done"}
    if args.dry_run or not gate_passed:
        _emit_job(payload, job_path)
        return 0 if gate_passed else 1
    if evidence["state"] == "promoted_unrecorded":
        job.update(
            job_path,
            destination_root=str(args.destination_root),
            stage=_stage_at_least(state["stage"], "done"),
        )
        _record_history(job_path, "deploy_new", f"promoted into {args.destination_root}")
    else:
        job.set_stage(job_path, "done")
    payload["stage"] = "done"
    _record_history(job_path, "deploy_finalize", f"finalized {args.destination_root}")
    _emit_job(payload, job_path)
    return 0


def _run_inventory(args: argparse.Namespace) -> int:
    root = args.path.resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)

    files: list[dict[str, object]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        classification = classify_extension(path)
        files.append(
            {
                "path": path.relative_to(root).as_posix(),
                "size": path.stat().st_size,
                "role": classification.role.value,
                "method": classification.method,
            }
        )

    _emit({"root": str(root), "files": files})
    return 0


def _run_nfo(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    episode_map = load(args.mapping)
    result = generate_mapped_episode_nfos(
        args.candidate_root,
        episode_map,
        dry_run=args.dry_run,
        force=args.force,
    )
    rewritten = bool(result.created or result.updated)
    stale_verify = rewritten and state.get("verify_status") == "passed"
    payload: dict[str, Any] = {
        "created": _path_list(result.created),
        "updated": _path_list(result.updated),
        "skipped": _path_list(result.skipped),
        "errors": result.errors,
    }
    if stale_verify:
        payload["messages"] = ["NFO rewritten — re-verify required before deploy"]
        if args.dry_run:
            payload["planned"] = {"clear_verify_status": True}
    _emit_job(payload, job_path)
    if result.errors:
        return 1
    if not args.dry_run:
        fields: dict[str, Any] = {
            "nfo_status": "complete",
            "episode_map_path": str(args.mapping.resolve()),
        }
        if stale_verify:
            fields["verify_status"] = None
        job.update(job_path, **fields)
        _record_history(
            job_path,
            "nfo",
            f"{args.candidate_root} created={len(result.created)} updated={len(result.updated)}",
        )
    return 0


def _locale_note_payload(entries: Sequence[dict[str, object]]) -> list[dict[str, str]]:
    """Make locale note entries JSON-safe by stringifying their path values."""
    return [{"video": str(entry.get("video")), "note": str(entry.get("note"))} for entry in entries]


def _collision_payload(entries: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    """Make collision entries JSON-safe by stringifying their path values."""
    payload: list[dict[str, object]] = []
    for entry in entries:
        sources = entry.get("sources")
        payload.append(
            {
                "video": str(entry.get("video")),
                "sources": [str(source) for source in sources] if isinstance(sources, list) else [],
                "normalized": entry.get("normalized"),
            }
        )
    return payload


def _run_organize(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    episode_map = load(args.mapping)
    result = organize_mapped_series(
        args.staging_root,
        args.organize_root,
        episode_map,
        dry_run=args.dry_run,
        transfer_mode=args.transfer,
        force_nfo=args.force_nfo,
        generate_nfo=not args.no_nfo,
    )
    payload: dict[str, Any] = {
        "files_placed": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.files_placed
        ],
        "already_placed": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.already_placed
        ],
        "subtitles": {
            "placed": [
                {"source": str(source), "destination": str(destination)}
                for source, destination in result.subtitles.placed
            ],
            "errors": result.subtitles.errors,
        },
        "subtitle_states": [
            {"path": str(path), "state": label} for path, label in result.subtitle_states
        ],
        "subtitle_collisions": _collision_payload(result.subtitle_collisions),
        "subtitle_locale_notes": _locale_note_payload(result.subtitle_locale_notes),
        "extras": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.extras
        ],
        "nfos": {
            "created": _path_list(result.nfos.created),
            "updated": _path_list(result.nfos.updated),
            "skipped": _path_list(result.nfos.skipped),
            "errors": result.nfos.errors,
        },
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    if result.errors or result.nfos.errors:
        return 1
    if not args.dry_run:
        fields: dict[str, Any] = {
            "media_type": "劇集",
            "episode_map_path": str(args.mapping.resolve()),
            "organize_output_root": str(args.organize_root.resolve()),
            "verify_status": None,
            "stage": _stage_at_least(state["stage"], "organize"),
        }
        if result.series_root is not None:
            fields["candidate_root"] = str(result.series_root)
        job.update(job_path, **fields)
        _record_history(
            job_path,
            "organize",
            f"{args.staging_root} -> {result.series_root or args.organize_root}",
        )
    return 0


def _run_organize_movie(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    result = organize_movie(
        args.staging_root,
        args.candidate_root,
        args.folder_name,
        dry_run=args.dry_run,
        main_video=args.main_video,
    )
    payload: dict[str, Any] = {
        "files_placed": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.files_placed
        ],
        "extras": [
            {"source": str(source), "destination": str(destination)}
            for source, destination in result.extras
        ],
        "subtitles": {
            "placed": [
                {"source": str(source), "destination": str(destination)}
                for source, destination in result.subtitles_placed
            ],
            "unpaired": _path_list(result.subtitles_unpaired),
            "errors": result.subtitle_errors,
        },
        "subtitle_states": [
            {"path": str(path), "state": label} for path, label in result.subtitle_states
        ],
        "subtitle_collisions": _collision_payload(result.subtitle_collisions),
        "subtitle_locale_notes": _locale_note_payload(result.subtitle_locale_notes),
        "extra_videos": list(result.extra_videos),
        "skipped": _path_list(result.skipped),
        "errors": result.errors,
    }
    _emit_job(payload, job_path)
    # Collision losers are skipped and reported, never failures.
    subtitle_failure = bool(result.subtitle_errors or result.subtitles_unpaired)
    if result.errors or subtitle_failure:
        return 1
    if not args.dry_run:
        fields: dict[str, Any] = {
            "media_type": "電影",
            "folder_name": args.folder_name,
            "verify_status": None,
            "stage": _stage_at_least(state["stage"], "organize"),
        }
        if result.movie_root is not None:
            fields["candidate_root"] = str(result.movie_root)
        job.update(job_path, **fields)
        _record_history(
            job_path,
            "organize",
            f"{args.staging_root} -> {result.movie_root or args.candidate_root}",
        )
    return 0


def _run_verify(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    episode_map = load(args.mapping)
    result = verify_mapped_library(args.candidate_root, episode_map)
    payload: dict[str, Any] = {"checked": result.checked, "errors": result.errors}
    _emit_job(payload, job_path)
    if result.errors:
        return 1
    job.update(
        job_path,
        verify_status="passed",
        stage=_stage_at_least(state["stage"], "verify"),
    )
    _record_history(job_path, "verify", f"{args.candidate_root} checked={len(result.checked)}")
    return 0


def _run_verify_movie(args: argparse.Namespace) -> int:
    job_path: Path = args.job
    state = _require_job(job_path)
    error = folder_name_error(args.folder_name)
    if error is not None:
        _emit_job({"checked": [], "errors": [error]}, job_path)
        return 1
    movie_dir = args.candidate_root.resolve() / args.folder_name
    errors: list[str] = []
    checked: list[str] = []
    if not movie_dir.is_dir():
        errors.append(f"Missing movie folder: {movie_dir}")
    else:
        videos = [path for path in movie_dir.iterdir() if path.is_file() and is_video(path)]
        checked.extend(str(path) for path in videos)
        if len(videos) != 1:
            errors.append(f"Expected exactly one movie video, found {len(videos)}")
    _emit_job({"checked": checked, "errors": errors}, job_path)
    if errors:
        return 1
    job.update(
        job_path,
        verify_status="passed",
        stage=_stage_at_least(state["stage"], "verify"),
    )
    _record_history(job_path, "verify", str(movie_dir))
    return 0


def _force_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except OSError, ValueError, AttributeError:
                pass


def main(argv: CLIArgs = None) -> int:
    """Run the command-line interface."""
    _force_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Handler | None = getattr(args, "handler", None)
    # preflight resolves env sources itself without mutating the environment.
    if getattr(args, "command", None) != "preflight":
        runtime_root, _source = config.runtime_root_from(getattr(args, "runtime_root", None))
        try:
            _load_share_env(runtime_root)
        except (OSError, UnicodeDecodeError) as exc:
            _emit({"errors": [f"Failed to read .env: {exc}"]})
            return 1
    if handler is None:
        parser.print_help()
        return 0

    try:
        return handler(args)
    except (InspectError, MappingError, NotionError, OSError, QBitError, ValueError) as exc:
        _emit({"errors": [str(exc)]})
        return 1
