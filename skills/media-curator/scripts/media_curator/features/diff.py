"""Read-only, file-level diff of two directory trees (no hashing).

Compares relative path sets and file byte sizes. Main-video files (role
``video``) decide the release verdict:

- same main-video path set, all sizes equal -> ``duplicate``
- same main-video path set, any size differs -> ``different_release``
- A's main-video path set strictly contains B's -> ``superset``
- B's strictly contains A's -> ``subset``
- otherwise -> ``incomparable``
"""

from __future__ import annotations

from pathlib import Path

from media_curator.core.media import is_subtitle, is_video

_ARTWORK_EXTS: set[str] = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tbn"}


def _role(path: Path) -> str:
    suffix = path.suffix.lower()
    if is_video(path):
        return "video"
    if is_subtitle(path):
        return "subtitle"
    if suffix == ".nfo":
        return "nfo"
    if suffix in _ARTWORK_EXTS:
        return "artwork"
    return "other"


def _tree_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    for path in root.rglob("*"):
        if path.is_file():
            files[path.relative_to(root).as_posix()] = path
    return files


def _verdict(a_mains: dict[str, int], b_mains: dict[str, int]) -> str:
    a_paths = set(a_mains)
    b_paths = set(b_mains)
    if a_paths == b_paths:
        return "duplicate" if a_mains == b_mains else "different_release"
    if a_paths > b_paths:
        return "superset"
    if b_paths > a_paths:
        return "subset"
    return "incomparable"


def diff_trees(a_root: Path, b_root: Path) -> dict[str, object]:
    """Compare two trees by relative path, byte size and media role."""
    a_files = _tree_files(a_root)
    b_files = _tree_files(b_root)

    entries: list[dict[str, object]] = []
    counts = {"only_a": 0, "only_b": 0, "same": 0, "diff": 0}
    a_mains: dict[str, int] = {}
    b_mains: dict[str, int] = {}

    for rel in sorted(set(a_files) | set(b_files)):
        a_path = a_files.get(rel)
        b_path = b_files.get(rel)
        a_size = a_path.stat().st_size if a_path is not None else None
        b_size = b_path.stat().st_size if b_path is not None else None
        if a_path is not None:
            role = _role(a_path)
        else:
            role = _role(b_path) if b_path is not None else "other"

        if a_path is None:
            status = "only_b"
        elif b_path is None:
            status = "only_a"
        elif a_size == b_size:
            status = "same"
        else:
            status = "diff"
        counts[status] += 1

        if role == "video":
            if a_size is not None:
                a_mains[rel] = a_size
            if b_size is not None:
                b_mains[rel] = b_size

        entries.append(
            {
                "path": rel,
                "a_size": a_size,
                "b_size": b_size,
                "role": role,
                "status": status,
            }
        )

    verdict = _verdict(a_mains, b_mains)
    summary: dict[str, object] = {
        **counts,
        "total": len(entries),
        "main_video_a": len(a_mains),
        "main_video_b": len(b_mains),
    }
    return {
        "a_root": str(a_root),
        "b_root": str(b_root),
        "files": entries,
        "summary": summary,
        "verdict": verdict,
    }
