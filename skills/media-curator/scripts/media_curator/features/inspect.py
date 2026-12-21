"""Media probing, frame extraction and subtitle-track state inspection.

Unlike ``classification.probe_role``, which raises when ffprobe is missing,
``subtitle_track_state`` degrades gracefully to filename-tag inference and
never raises on a missing ffprobe binary. ``probe`` and ``frames`` still raise
``InspectError`` so callers can decide.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_PROBE_TIMEOUT = 30
_FFMPEG_TIMEOUT = 60

# Embedded-subtitle filename tag vocabulary lives here only.
_EMBEDDED_TAGS: tuple[str, ...] = (
    "SRTx2",
    "ASSx2",
    "SRT",
    "ASS",
    "内嵌",
    "内封",
    "Sub(",
    "CHS&CHT",
    "簡日",
)
_EXTERNAL_TAGS: tuple[str, ...] = ("外挂", "外掛")


class InspectError(RuntimeError):
    """Raised when ffprobe/ffmpeg is missing or fails."""


@dataclass(frozen=True)
class SubtitleState:
    """Three-state embedded-subtitle assessment for a video file."""

    state: str
    reason: str


def probe_available() -> bool:
    """Return True when an ffprobe binary is on PATH."""
    return shutil.which("ffprobe") is not None


def _float_or_none(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, str)):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _int_or_none(value: object) -> int | None:
    return value if type(value) is int else None


def probe(path: Path) -> dict[str, object]:
    """Probe a media file with ffprobe and return normalized metadata."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise InspectError("ffprobe is not available on PATH")

    try:
        result = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=_PROBE_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InspectError(f"ffprobe failed for {path}: {exc}") from exc

    if result.returncode != 0:
        raise InspectError(f"ffprobe failed for {path}: {result.stderr.strip()}")

    try:
        value: Any = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise InspectError(f"ffprobe returned invalid JSON for {path}") from exc
    if not isinstance(value, dict):
        raise InspectError(f"ffprobe returned no data for {path}")

    raw_streams = value.get("streams")
    streams: list[dict[str, Any]] = (
        [stream for stream in raw_streams if isinstance(stream, dict)]
        if isinstance(raw_streams, list)
        else []
    )
    raw_format = value.get("format")
    fmt: dict[str, Any] = raw_format if isinstance(raw_format, dict) else {}

    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    subtitle_count = sum(1 for s in streams if s.get("codec_type") == "subtitle")

    video_codec = video.get("codec_name") if video is not None else None
    return {
        "runtime_seconds": _float_or_none(fmt.get("duration")),
        "width": _int_or_none(video.get("width")) if video is not None else None,
        "height": _int_or_none(video.get("height")) if video is not None else None,
        "video_codec": video_codec if isinstance(video_codec, str) else None,
        "audio_streams": [
            {
                "codec": s.get("codec_name") if isinstance(s.get("codec_name"), str) else None,
                "channels": _int_or_none(s.get("channels")),
                "language": s.get("language") if isinstance(s.get("language"), str) else None,
            }
            for s in audio
        ],
        "subtitle_stream_count": subtitle_count,
    }


def frames(
    path: Path,
    positions: Sequence[float],
    out_dir: Path,
    runtime_seconds: float | None = None,
) -> list[Path]:
    """Extract JPEG frames at fractional runtime positions (0.0-1.0).

    Filenames are ``frame_<pct>.jpg`` where pct is the rounded percentage.
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise InspectError("ffmpeg is not available on PATH")

    runtime = runtime_seconds
    if runtime is None:
        runtime_value = probe(path).get("runtime_seconds")
        runtime = runtime_value if isinstance(runtime_value, float) else None
    if runtime is None or runtime <= 0:
        raise InspectError(f"runtime unknown for {path}")

    for position in positions:
        if not 0.0 <= position <= 1.0:
            raise ValueError(f"frame position must be between 0 and 1: {position}")

    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    for position in positions:
        seconds = runtime * position
        out_path = out_dir / f"frame_{round(position * 100)}.jpg"
        try:
            result = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{seconds:.3f}",
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=w='min(640,iw)':h=-2",
                    str(out_path),
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=_FFMPEG_TIMEOUT,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise InspectError(f"ffmpeg failed for {path}: {exc}") from exc

        if result.returncode != 0:
            raise InspectError(f"ffmpeg failed for {path}: {result.stderr.strip()}")
        outputs.append(out_path)
    return outputs


def subtitle_track_state(path: Path) -> SubtitleState:
    """Assess embedded subtitles from ffprobe, falling back to filename tags.

    Never raises on a missing ffprobe binary. A successful probe is
    authoritative and reports its count (including 0) as ``verified``.
    """
    if shutil.which("ffprobe") is not None:
        try:
            info = probe(path)
        except InspectError:
            pass
        else:
            count = info.get("subtitle_stream_count")
            if isinstance(count, int):
                return SubtitleState("verified", f"embedded streams: {count}")

    lowered = path.name.lower()
    for token in _EMBEDDED_TAGS:
        if token.lower() in lowered:
            return SubtitleState("inferred", f"filename tag: {token}")

    if any(tag in path.name for tag in _EXTERNAL_TAGS):
        return SubtitleState("uninferable", "external-sidecar marker")
    return SubtitleState("uninferable", "no tag evidence")
