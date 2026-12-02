"""File classification with deterministic validation for agent suggestions."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from media_curator.core.media import is_audio, is_subtitle, is_video


class ClassificationError(ValueError):
    """Raised when a file classification cannot be trusted."""


class MediaRole(StrEnum):
    """Supported media roles."""

    VIDEO = "video"
    AUDIO = "audio"
    SUBTITLE = "subtitle"
    EXTRA = "extra"
    IGNORE = "ignore"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class FileClassification:
    """A detected or proposed role for one file."""

    path: Path
    role: MediaRole
    method: Literal["extension", "agent"]
    confidence: float | None = None
    reason: str | None = None


def classify_extension(path: Path) -> FileClassification:
    """Classify a known extension without inspecting file contents."""
    if is_video(path):
        role = MediaRole.VIDEO
    elif is_audio(path):
        role = MediaRole.AUDIO
    elif is_subtitle(path):
        role = MediaRole.SUBTITLE
    else:
        role = MediaRole.UNKNOWN
    return FileClassification(path=path, role=role, method="extension")


def agent_classification(
    path: Path,
    role: MediaRole,
    *,
    confidence: float | None = None,
    reason: str | None = None,
) -> FileClassification:
    """Record an agent-proposed role for later deterministic validation."""
    if role is MediaRole.UNKNOWN:
        raise ClassificationError("agent classification must propose a concrete role")
    if confidence is not None and not 0 <= confidence <= 1:
        raise ClassificationError("confidence must be between 0 and 1")
    return FileClassification(
        path=path,
        role=role,
        method="agent",
        confidence=confidence,
        reason=reason,
    )


def probe_role(path: Path) -> MediaRole:
    """Detect media role with ffprobe when available."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise ClassificationError("ffprobe is required to validate unknown file types")

    try:
        result = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ClassificationError(f"ffprobe failed for {path}: {exc}") from exc

    if result.returncode != 0:
        raise ClassificationError(f"ffprobe failed for {path}: {result.stderr.strip()}")

    try:
        value: Any = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ClassificationError(f"ffprobe returned invalid JSON for {path}") from exc

    if not isinstance(value, dict) or not isinstance(value.get("streams"), list):
        raise ClassificationError(f"ffprobe returned no streams for {path}")

    codec_types = {
        stream.get("codec_type")
        for stream in value["streams"]
        if isinstance(stream, dict) and isinstance(stream.get("codec_type"), str)
    }
    if "video" in codec_types:
        return MediaRole.VIDEO
    if "audio" in codec_types:
        return MediaRole.AUDIO
    if "subtitle" in codec_types:
        return MediaRole.SUBTITLE
    raise ClassificationError(f"ffprobe found no supported media stream in {path}")


def validate_classification(path: Path, classification: FileClassification) -> None:
    """Validate a classification before any file operation."""
    if classification.path != path:
        raise ClassificationError("classification path does not match the requested file")
    if not path.is_file():
        raise ClassificationError(f"not a file: {path}")
    if classification.role is MediaRole.UNKNOWN:
        raise ClassificationError(f"unknown file role: {path}")

    if classification.method == "agent" and classification.role in {
        MediaRole.VIDEO,
        MediaRole.AUDIO,
        MediaRole.SUBTITLE,
    }:
        detected = probe_role(path)
        if detected is not classification.role:
            raise ClassificationError(
                f"agent proposed {classification.role.value}, ffprobe detected {detected.value}"
            )
