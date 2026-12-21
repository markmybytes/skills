"""Shared subtitle pairing and destination naming rules."""

from __future__ import annotations

import re
from pathlib import Path

VOBSUB_EXTENSIONS = {".idx", ".sub"}

# Tier 1: explicit regional tags pass through as lowercase canonical tags.
_EXPLICIT_REGIONAL = {"zh-cn", "zh-tw", "zh-hk"}
_SCRIPT_GENERAL = {"zh-hans", "zh-hant"}
_DOTTED_TAG = re.compile(r"^[a-z]{2}-[a-z]{2,4}$")
_TWO_LETTER = re.compile(r"^[a-z]{2}$")

# Tier 2: generic markers collapse to script-general Chinese or other languages.
_SIMPLIFIED = {"chs", "sc", "gb", "gbk", "gb2312"}
_TRADITIONAL = {"cht", "tc", "big5", "繁"}
_OTHER_LANGUAGES = {"eng": "en", "jpn": "ja", "jp": "ja"}

_CHINESE_FAMILY = _EXPLICIT_REGIONAL | _SCRIPT_GENERAL
_TRADITIONAL_FAMILY = {"zh-hant", "zh-tw", "zh-hk"}
_CANONICAL_LANGUAGES = _CHINESE_FAMILY | set(_OTHER_LANGUAGES.values())
FLAG_TOKENS = {"forced", "sdh", "signs", "hi", "cc", "sub", "subs", "foreign", "default"}


def pairs_with_stem(subtitle: Path, video_stem: str) -> bool:
    """Whether a subtitle filename is prefixed by the video stem."""
    return subtitle.name.startswith((f"{video_stem}.", f"{video_stem}_", f"{video_stem} -"))


def normalize_locale_token(token: str) -> str:
    """Normalize one locale token through the explicit-regional and generic tiers."""
    lowered = token.lower().strip()
    if lowered in _EXPLICIT_REGIONAL or lowered in _SCRIPT_GENERAL:
        return lowered
    if _DOTTED_TAG.fullmatch(lowered):
        return lowered
    if lowered in _SIMPLIFIED:
        return "zh-hans"
    if lowered in _TRADITIONAL:
        return "zh-hant"
    if lowered in _OTHER_LANGUAGES:
        return _OTHER_LANGUAGES[lowered]
    return token


def _is_language_token(token: str) -> bool:
    lowered = token.lower()
    if not lowered or lowered in FLAG_TOKENS:
        return False
    if (
        lowered in _EXPLICIT_REGIONAL
        or lowered in _SCRIPT_GENERAL
        or lowered in _SIMPLIFIED
        or lowered in _TRADITIONAL
        or lowered in _OTHER_LANGUAGES
    ):
        return True
    return bool(_DOTTED_TAG.fullmatch(lowered) or _TWO_LETTER.fullmatch(lowered))


def _split_language_token(token: str) -> list[str] | None:
    parts = [part for part in re.split(r"[&+]", token) if part]
    if not parts or not all(_is_language_token(part) for part in parts):
        return None
    return parts


def is_recognized_language_token(token: str) -> bool:
    """Whether locale normalization recognizes a token as a language tag."""
    normalized = normalize_locale_token(token)
    lowered = normalized.lower()
    return (
        normalized != token
        or lowered in _CANONICAL_LANGUAGES
        or bool(_DOTTED_TAG.fullmatch(lowered))
    )


def _is_native(token: str, original_language: str | None) -> bool:
    """Whether a normalized locale token belongs to the original language family."""
    if original_language is None:
        return False
    if token == original_language:
        return True
    if original_language == "zh":
        return token == "zh" or token in _CHINESE_FAMILY or token.startswith("zh-")
    return False


def resolve_subtitle_locale(
    tokens: list[str], *, original_language: str | None
) -> tuple[str, list[str]]:
    """Resolve filename language tokens, applying the non-native and family rules."""
    normalized: list[str] = []
    for token in tokens:
        parts = _split_language_token(token) or [token]
        for part in parts:
            normalized.append(normalize_locale_token(part))
    distinct = list(dict.fromkeys(normalized))
    if not distinct:
        return "", []

    if len(distinct) == 1:
        tag = distinct[0]
        if original_language is not None and all(
            _is_native(item, original_language) for item in distinct
        ):
            return tag, ["native_only_possible_sdh"]
        return tag, []

    candidates = distinct
    if original_language is not None:
        candidates = [item for item in distinct if not _is_native(item, original_language)]
        if not candidates:
            return distinct[0], ["native_only_possible_sdh"]

    if len(candidates) == 1:
        return candidates[0], []
    if all(item in _CHINESE_FAMILY for item in candidates):
        if any(item in _TRADITIONAL_FAMILY for item in candidates):
            return "zh-hant", []
        return "zh-hans", []
    return candidates[0], ["ambiguous_multi_language"]


def normalized_subtitle_name_with_notes(
    subtitle: Path, video_stem: str, original_language: str | None = None
) -> tuple[str, list[str]]:
    """Rebuild a subtitle name with locale tokens normalized, plus locale notes."""
    suffix = subtitle.stem[len(video_stem) :].lstrip(" ._-")
    raw_tokens = [token for token in suffix.split(".") if token]
    language_tokens: list[str] = []
    non_language: list[str] = []
    for token in raw_tokens:
        parts = _split_language_token(token)
        if parts is None:
            non_language.append(token)
            continue
        language_tokens.extend(parts)

    if not language_tokens:
        stem = ".".join((video_stem, *non_language))
        return f"{stem}{subtitle.suffix.lower()}", []

    resolved, notes = resolve_subtitle_locale(language_tokens, original_language=original_language)
    flags = [token for token in non_language if token.lower() in FLAG_TOKENS]
    kept = [token for token in non_language if token.lower() not in FLAG_TOKENS]
    stem = ".".join((video_stem, *kept, resolved, *flags))
    return f"{stem}{subtitle.suffix.lower()}", notes


def normalized_subtitle_name(
    subtitle: Path, video_stem: str, original_language: str | None = None
) -> str:
    """Rebuild a subtitle name with locale tokens normalized and combined."""
    name, _notes = normalized_subtitle_name_with_notes(subtitle, video_stem, original_language)
    return name
