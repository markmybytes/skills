"""Pattern matching for TV episodes and natural sorting."""

from __future__ import annotations

import re
from pathlib import Path

EPISODE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)\bS(\d{1,2})E(\d{1,3})\b"),
    re.compile(r"\[(\d{1,3})\]"),
]

type NaturalSortKey = tuple[str | int, ...]


def has_episode_pattern(name: str) -> bool:
    """Check if a filename contains an episode pattern."""
    return any(pattern.search(name) for pattern in EPISODE_PATTERNS)


def natural_sort_key(path: Path) -> NaturalSortKey:
    """Generate a natural sort key for a path."""
    return tuple(
        int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)
    )
