"""Tests for shared subtitle pairing and destination naming."""

from __future__ import annotations

from pathlib import Path

import pytest

from media_curator.features.subtitles.naming import (
    normalized_subtitle_name,
    pairs_with_stem,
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
        ("Show - 01.cht.srt", "Show - 01.zh-Hant.srt"),
        ("Show - 01.CHT.srt", "Show - 01.zh-Hant.srt"),
        ("Show - 01_chs.ass", "Show - 01.zh-CN.ass"),
        ("Show - 01 - signs.ass", "Show - 01.signs.ass"),
        ("Show - 01.chs.forced.srt", "Show - 01.zh-CN.forced.srt"),
        ("Show - 01.eng.sdh.srt", "Show - 01.en.sdh.srt"),
        ("Show - 01.zho.SRT", "Show - 01.zho.srt"),
    ],
)
def test_normalized_subtitle_name(name: str, expected: str) -> None:
    assert normalized_subtitle_name(Path(name), "Show - 01") == expected


def test_locale_aliases_cover_common_chinese_codes() -> None:
    assert normalized_subtitle_name(Path("Movie.zh-tw.srt"), "Movie") == "Movie.zh-Hant.srt"
    assert normalized_subtitle_name(Path("Movie.zh-hk.srt"), "Movie") == "Movie.zh-Hant.srt"
    assert normalized_subtitle_name(Path("Movie.sc.srt"), "Movie") == "Movie.zh-CN.srt"
    assert normalized_subtitle_name(Path("Movie.jpn.srt"), "Movie") == "Movie.ja.srt"
