"""Action queue pattern for batching operations."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .fileops import FileOps

type Action = tuple[Callable[..., object], tuple[object, ...], dict[str, object], str]


class ActionQueue:
    """Queue for batching file operations with dry-run support."""

    def __init__(self, fops: FileOps) -> None:
        """Initialize the action queue."""
        self.fops = fops
        self._q: list[Action] = []

    def add(self, func: Callable[..., object], *args: Any, desc: str = "", **kwargs: Any) -> None:
        """Add an action to the queue."""
        self._q.append((func, args, kwargs, desc))

    def commit(self) -> None:
        """Execute all queued actions."""
        if self.fops.dry:
            if not self._q:
                self.fops._log("[DRY-RUN] No actions.")
                return
            self.fops._log("[DRY-RUN] Planned actions:")
            for _, _, _, desc in self._q:
                self.fops._log(desc if desc else "[DRY-RUN] action")
            return
        for func, args, kwargs, _ in self._q:
            func(*args, **kwargs)

    def clear(self) -> None:
        """Clear all queued actions without executing."""
        self._q.clear()
