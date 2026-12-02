"""Command-line interface for media-curator."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from media_curator import __version__
from media_curator.classification import classify_extension
from media_curator.features.nfo.api import generate_mapped_episode_nfos
from media_curator.features.organize.mapped import organize_mapped_series
from media_curator.mapping import MappingError, load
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
        default="hardlink",
    )

    verify = subparsers.add_parser("verify", help="Verify mapped paths and NFO contents")
    verify.add_argument("library", type=Path)
    verify.add_argument("--mapping", type=Path, required=True)

    return parser


def _emit(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _path_list(paths: Sequence[Path]) -> list[str]:
    return [str(path) for path in paths]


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


def _run_verify(args: argparse.Namespace) -> int:
    episode_map = load(args.mapping)
    result = verify_mapped_library(args.library, episode_map)
    _emit({"checked": result.checked, "errors": result.errors})
    return 1 if result.errors else 0


def main(argv: CLIArgs = None) -> int:
    """Run the command-line interface."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    try:
        if args.command == "inventory":
            return _run_inventory(args)
        if args.command == "nfo":
            return _run_nfo(args)
        if args.command == "organize":
            return _run_organize(args)
        if args.command == "verify":
            return _run_verify(args)
    except (MappingError, OSError, ValueError) as exc:
        _emit({"errors": [str(exc)]})
        return 1

    parser.error(f"unknown command: {args.command}")
    return 2
