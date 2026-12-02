"""Command-line interface for media-curator."""

import argparse
import json
import os
from collections.abc import Sequence
from pathlib import Path

from media_curator import __version__
from media_curator.campaign import load as load_campaign
from media_curator.classification import classify_extension
from media_curator.core.media import is_video
from media_curator.features.nfo.api import generate_mapped_episode_nfos
from media_curator.features.organize.mapped import organize_mapped_series
from media_curator.features.organize.movie import folder_name_error, organize_movie
from media_curator.features.replace import promote_candidate, replace_candidate
from media_curator.features.staging import stage_copy
from media_curator.features.subtitles.mapped import place_staged_subtitles
from media_curator.mapping import MappingError, load
from media_curator.services.qbittorrent import QBitClient, QBitConfig, QBitError
from media_curator.verification import verify_mapped_library

type CLIArgs = Sequence[str] | None


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(
        prog="media-curator",
        description="Deterministic media organization worker",
    )
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command")

    qbit_list = subparsers.add_parser("qbit-list", help="List qBittorrent torrents as JSON")
    qbit_list.add_argument("--hash", action="append", default=[])

    qbit_export = subparsers.add_parser("qbit-export", help="Export a .torrent file")
    qbit_export.add_argument("hash")
    qbit_export.add_argument("destination", type=Path)

    inventory = subparsers.add_parser("inventory", help="List files and detected roles")
    inventory.add_argument("path", type=Path)

    nfo = subparsers.add_parser("nfo", help="Generate NFO files from an episode map")
    nfo.add_argument("root", type=Path)
    nfo.add_argument("--mapping", type=Path, required=True)
    nfo.add_argument("--dry-run", action="store_true")
    nfo.add_argument("--force", action="store_true")

    organize = subparsers.add_parser("organize", help="Place mapped episodes in a library")
    organize.add_argument("source", type=Path)
    organize.add_argument("output", type=Path)
    organize.add_argument("--mapping", type=Path, required=True)
    organize.add_argument("--dry-run", action="store_true")
    organize.add_argument("--force-nfo", action="store_true")
    organize.add_argument(
        "--transfer",
        choices=("move", "hardlink", "copy"),
        default="move",
    )

    status = subparsers.add_parser("status", help="Show campaign status")
    status.add_argument("--campaign", type=Path, required=True)

    subtitles = subparsers.add_parser("subtitles", help="Place staged subtitle sidecars")
    subtitles.add_argument("staging", type=Path)
    subtitles.add_argument("candidate", type=Path)
    subtitles.add_argument("--mapping", type=Path, required=True)
    subtitles.add_argument("--dry-run", action="store_true")

    stage = subparsers.add_parser("stage", help="Copy qBit content to media staging")
    stage.add_argument("--source", type=Path, required=True)
    stage.add_argument("--staging", type=Path, required=True)
    stage.add_argument("--campaign", type=Path)
    stage.add_argument("--dry-run", action="store_true")

    promote = subparsers.add_parser("promote", help="Move a new candidate into a library")
    promote.add_argument("--candidate", type=Path, required=True)
    promote.add_argument("--destination", type=Path, required=True)
    promote.add_argument("--dry-run", action="store_true")

    replace = subparsers.add_parser("replace", help="Replace an existing show or season")
    replace.add_argument("--candidate", type=Path, required=True)
    replace.add_argument("--target", type=Path, required=True)
    replace.add_argument("--scope", choices=("series", "season"), required=True)
    replace.add_argument("--season", type=int)
    replace.add_argument("--dry-run", action="store_true")

    organize_movie_parser = subparsers.add_parser(
        "organize-movie", help="Place one movie release into a library"
    )
    organize_movie_parser.add_argument("source", type=Path)
    organize_movie_parser.add_argument("library", type=Path)
    organize_movie_parser.add_argument("--folder-name", required=True)
    organize_movie_parser.add_argument("--dry-run", action="store_true")

    verify = subparsers.add_parser("verify", help="Verify mapped paths and NFO contents")
    verify.add_argument("library", type=Path)
    verify.add_argument("--mapping", type=Path, required=True)

    verify_movie = subparsers.add_parser("verify-movie", help="Verify one organized movie")
    verify_movie.add_argument("library", type=Path)
    verify_movie.add_argument("--folder-name", required=True)

    return parser


def _emit(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _path_list(paths: Sequence[Path]) -> list[str]:
    return [str(path) for path in paths]


def _qbit_client() -> QBitClient:
    base_url = os.environ.get("QBIT_URL")
    if not base_url:
        raise ValueError("QBIT_URL is required")
    api_key = os.environ.get("QBIT_API_KEY")
    if not api_key:
        raise ValueError("QBIT_API_KEY is required")
    return QBitClient(QBitConfig(base_url=base_url, api_key=api_key))


def _run_qbit_list(args: argparse.Namespace) -> int:
    torrents = _qbit_client().torrents(args.hash or None)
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
                    "size": torrent.size,
                    "complete": torrent.is_complete,
                }
                for torrent in torrents
            ]
        }
    )
    return 0


def _run_qbit_export(args: argparse.Namespace) -> int:
    _qbit_client().export_torrent(args.hash, args.destination)
    _emit({"exported": str(args.destination), "hash": args.hash})
    return 0


def _run_status(args: argparse.Namespace) -> int:
    _emit(load_campaign(args.campaign))
    return 0


def _run_subtitles(args: argparse.Namespace) -> int:
    episode_map = load(args.mapping)
    result = place_staged_subtitles(
        args.staging,
        args.candidate,
        episode_map,
        dry_run=args.dry_run,
    )
    _emit(
        {
            "placed": [
                {"source": str(source), "destination": str(destination)}
                for source, destination in result.placed
            ],
            "skipped": _path_list(result.skipped),
            "unpaired": _path_list(result.unpaired),
            "errors": result.errors,
        }
    )
    return 1 if result.errors or result.unpaired else 0


def _run_stage(args: argparse.Namespace) -> int:
    result = stage_copy(
        args.source,
        args.staging,
        dry_run=args.dry_run,
        campaign_path=args.campaign,
    )
    _emit(
        {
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
    )
    return 1 if result.errors else 0


def _run_promote(args: argparse.Namespace) -> int:
    result = promote_candidate(args.candidate, args.destination, dry_run=args.dry_run)
    _emit(
        {
            "destination": str(result.destination),
            "errors": result.errors,
        }
    )
    return 1 if result.errors else 0


def _run_replace(args: argparse.Namespace) -> int:
    result = replace_candidate(
        args.candidate,
        args.target,
        scope=args.scope,
        season=args.season,
        dry_run=args.dry_run,
    )
    _emit(
        {
            "inherited": [
                {"source": str(source), "destination": str(destination)}
                for source, destination in result.inherited
            ],
            "backup": str(result.backup) if result.backup is not None else None,
            "destination": str(result.destination),
            "errors": result.errors,
        }
    )
    return 1 if result.errors else 0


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
    episode_map = load(args.mapping)
    result = generate_mapped_episode_nfos(
        args.root,
        episode_map,
        dry_run=args.dry_run,
        force=args.force,
    )
    _emit(
        {
            "created": _path_list(result.created),
            "updated": _path_list(result.updated),
            "skipped": _path_list(result.skipped),
            "errors": result.errors,
        }
    )
    return 1 if result.errors else 0


def _run_organize(args: argparse.Namespace) -> int:
    episode_map = load(args.mapping)
    result = organize_mapped_series(
        args.source,
        args.output,
        episode_map,
        dry_run=args.dry_run,
        transfer_mode=args.transfer,
        force_nfo=args.force_nfo,
    )
    _emit(
        {
            "files_placed": [
                {"source": str(source), "destination": str(destination)}
                for source, destination in result.files_placed
            ],
            "subtitles": {
                "placed": [
                    {"source": str(source), "destination": str(destination)}
                    for source, destination in result.subtitles.placed
                ],
                "errors": result.subtitles.errors,
            },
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
    )
    return 1 if result.errors or result.nfos.errors else 0


def _run_organize_movie(args: argparse.Namespace) -> int:
    result = organize_movie(
        args.source,
        args.library,
        args.folder_name,
        dry_run=args.dry_run,
    )
    _emit(
        {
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
            "skipped": _path_list(result.skipped),
            "errors": result.errors,
        }
    )
    return 1 if result.errors or result.subtitle_errors or result.subtitles_unpaired else 0


def _run_verify(args: argparse.Namespace) -> int:
    episode_map = load(args.mapping)
    result = verify_mapped_library(args.library, episode_map)
    _emit({"checked": result.checked, "errors": result.errors})
    return 1 if result.errors else 0


def _run_verify_movie(args: argparse.Namespace) -> int:
    error = folder_name_error(args.folder_name)
    if error is not None:
        _emit({"checked": [], "errors": [error]})
        return 1
    movie_dir = args.library.resolve() / args.folder_name
    errors: list[str] = []
    checked: list[str] = []
    if not movie_dir.is_dir():
        errors.append(f"Missing movie folder: {movie_dir}")
    else:
        videos = [path for path in movie_dir.iterdir() if path.is_file() and is_video(path)]
        checked.extend(str(path) for path in videos)
        if len(videos) != 1:
            errors.append(f"Expected exactly one movie video, found {len(videos)}")
    _emit({"checked": checked, "errors": errors})
    return 1 if errors else 0


def main(argv: CLIArgs = None) -> int:
    """Run the command-line interface."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    try:
        if args.command == "qbit-list":
            return _run_qbit_list(args)
        if args.command == "qbit-export":
            return _run_qbit_export(args)
        if args.command == "status":
            return _run_status(args)
        if args.command == "subtitles":
            return _run_subtitles(args)
        if args.command == "stage":
            return _run_stage(args)
        if args.command == "promote":
            return _run_promote(args)
        if args.command == "replace":
            return _run_replace(args)
        if args.command == "inventory":
            return _run_inventory(args)
        if args.command == "nfo":
            return _run_nfo(args)
        if args.command == "organize":
            return _run_organize(args)
        if args.command == "organize-movie":
            return _run_organize_movie(args)
        if args.command == "verify":
            return _run_verify(args)
        if args.command == "verify-movie":
            return _run_verify_movie(args)
    except (MappingError, OSError, QBitError, ValueError) as exc:
        _emit({"errors": [str(exc)]})
        return 1

    parser.error(f"unknown command: {args.command}")
    return 2
