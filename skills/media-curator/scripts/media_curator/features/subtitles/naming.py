"""Shared subtitle pairing and destination naming rules."""

from __future__ import annotations

from pathlib import Path

LOCALE_ALIASES = {
    "chs": "zh-CN",
    "sc": "zh-CN",
    "zh-cn": "zh-CN",
    "cht": "zh-Hant",
    "tc": "zh-Hant",
    "zh-tw": "zh-Hant",
    "zh-hk": "zh-Hant",
    "eng": "en",
    "jpn": "ja",
}


def pairs_with_stem(subtitle: Path, video_stem: str) -> bool:
    """Whether a subtitle filename is prefixed by the video stem."""
    return subtitle.name.startswith((f"{video_stem}.", f"{video_stem}_", f"{video_stem} -"))


def normalized_subtitle_name(subtitle: Path, video_stem: str) -> str:
    """Rebuild a subtitle name with locale aliases applied to each token."""
    suffix = subtitle.stem[len(video_stem) :].lstrip(" ._-")
    tokens = [LOCALE_ALIASES.get(token.lower(), token) for token in suffix.split(".") if token]
    stem = ".".join((video_stem, *tokens))
    return f"{stem}{subtitle.suffix.lower()}"
