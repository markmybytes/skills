"""Tests for shared subtitle pairing and destination naming."""

from __future__ import annotations

from pathlib import Path

import pytest

from media_curator.features.subtitles.naming import (
    normalize_locale_token,
    normalized_subtitle_name,
    pairs_with_stem,
    resolve_subtitle_locale,
)


@pytest.mark.parametrize(
    ("name", "pairs"),
    [
        ("Show - 01.srt", True),
        ("Show - 01.cht.srt", True),
        ("Show - 01_chs.ass", True),
        ("Show - 01 - signs.ass", True),
        ("Show - 010.cht.srt", False),
        ("Show - 02.cht.srt", False),
        ("Other.cht.srt", False),
    ],
)
def test_pairs_with_stem(name: str, pairs: bool) -> None:
    assert pairs_with_stem(Path(name), "Show - 01") is pairs


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Show - 01.srt", "Show - 01.srt"),
        ("Show - 01.cht.srt", "Show - 01.zh-hant.srt"),
        ("Show - 01.CHT.srt", "Show - 01.zh-hant.srt"),
        ("Show - 01_chs.ass", "Show - 01.zh-hans.ass"),
        ("Show - 01 - signs.ass", "Show - 01.signs.ass"),
        ("Show - 01.chs.forced.srt", "Show - 01.zh-hans.forced.srt"),
        ("Show - 01.eng.sdh.srt", "Show - 01.en.sdh.srt"),
        ("Show - 01.zho.SRT", "Show - 01.zho.srt"),
        ("Show - 01.chs.1080p.srt", "Show - 01.1080p.zh-hans.srt"),
        ("Show - 01.1080p.chs.forced.srt", "Show - 01.1080p.zh-hans.forced.srt"),
    ],
)
def test_normalized_subtitle_name(name: str, expected: str) -> None:
    assert normalized_subtitle_name(Path(name), "Show - 01") == expected


def test_locale_aliases_cover_common_chinese_codes() -> None:
    assert normalized_subtitle_name(Path("Movie.zh-tw.srt"), "Movie") == "Movie.zh-tw.srt"
    assert normalized_subtitle_name(Path("Movie.zh-hk.srt"), "Movie") == "Movie.zh-hk.srt"
    assert normalized_subtitle_name(Path("Movie.zh-cn.srt"), "Movie") == "Movie.zh-cn.srt"
    assert normalized_subtitle_name(Path("Movie.sc.srt"), "Movie") == "Movie.zh-hans.srt"
    assert normalized_subtitle_name(Path("Movie.jpn.srt"), "Movie") == "Movie.ja.srt"


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("chs", "zh-hans"),
        ("sc", "zh-hans"),
        ("gb", "zh-hans"),
        ("big5", "zh-hant"),
        ("cht", "zh-hant"),
        ("tc", "zh-hant"),
        ("繁", "zh-hant"),
        ("CHT", "zh-hant"),
        ("ZH-CN", "zh-cn"),
        ("zh-TW", "zh-tw"),
        ("zh-Hans", "zh-hans"),
        ("EN-US", "en-us"),
        ("eng", "en"),
        ("jpn", "ja"),
        ("foo", "foo"),
        ("forced", "forced"),
    ],
)
def test_normalize_locale_token(token: str, expected: str) -> None:
    assert normalize_locale_token(token) == expected


def test_compound_token_collapses_through_dual_language_rule() -> None:
    assert normalized_subtitle_name(Path("Movie.chs&cht.srt"), "Movie") == "Movie.zh-hant.srt"


def test_normalized_name_uses_original_language_context() -> None:
    path = Path("Show - 01.jpn.eng.srt")
    assert normalized_subtitle_name(path, "Show - 01", "ja") == "Show - 01.en.srt"
    assert normalized_subtitle_name(Path("Show - 01.jpn.srt"), "Show - 01", "ja") == (
        "Show - 01.ja.srt"
    )


@pytest.mark.parametrize(
    ("tokens", "original_language", "expected"),
    [
        (["chs", "cht"], None, ("zh-hant", [])),
        (["chs&cht"], None, ("zh-hant", [])),
        (["zh-cn", "zh-tw"], None, ("zh-hant", [])),
        (["cht", "eng"], "zh", ("en", [])),
        (["cht"], "zh", ("zh-hant", ["native_only_possible_sdh"])),
        (["jp", "en"], None, ("ja", ["ambiguous_multi_language"])),
        (["jp", "en"], "ja", ("en", [])),
        (["jpn"], "ja", ("ja", ["native_only_possible_sdh"])),
        (["jpn", "ja"], "ja", ("ja", ["native_only_possible_sdh"])),
        (["chs"], None, ("zh-hans", [])),
        ([], None, ("", [])),
    ],
)
def test_resolve_subtitle_locale(
    tokens: list[str],
    original_language: str | None,
    expected: tuple[str, list[str]],
) -> None:
    assert resolve_subtitle_locale(tokens, original_language=original_language) == expected


def test_zh_original_resolves_bilingual_cht_eng_to_english() -> None:
    path = Path("Show - 01.cht&eng.srt")
    assert normalized_subtitle_name(path, "Show - 01", "zh") == "Show - 01.en.srt"


def test_language_tag_moves_rightmost_before_flags() -> None:
    assert normalized_subtitle_name(Path("Movie.chs.1080p.srt"), "Movie") == (
        "Movie.1080p.zh-hans.srt"
    )
    assert normalized_subtitle_name(Path("Movie.chs.forced.srt"), "Movie") == (
        "Movie.zh-hans.forced.srt"
    )
