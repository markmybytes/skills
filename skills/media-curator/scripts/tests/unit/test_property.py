"""Property-based invariants for naming, mapping, and subtitle rename safety."""

from __future__ import annotations

import json
import string
import tempfile
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from media_curator.features.organize.movie import folder_name_error
from media_curator.features.subtitles.naming import (
    FLAG_TOKENS,
    is_recognized_language_token,
    normalize_locale_token,
    normalized_subtitle_name_with_notes,
    resolve_subtitle_locale,
)
from media_curator.features.subtitles.resolve import apply_subtitle_renames
from media_curator.mapping import MappingError, load


def _prop(max_examples: int) -> settings:
    return settings(
        max_examples=max_examples,
        derandomize=True,
        deadline=None,
        suppress_health_check=[HealthCheck.function_scoped_fixture],
    )


_PRINTABLE_NON_PATH = st.characters(
    blacklist_categories=("Cc", "Cs", "Cn", "Zl", "Zp"),
    blacklist_characters="/\\",
)
_SAFE_PATH_TEXT = st.characters(
    blacklist_categories=("Cc", "Cs", "Cn", "Zl", "Zp"),
    blacklist_characters='/\\:*?"<>|',
)
_SUBTITLE_EXTENSIONS = st.sampled_from([".srt", ".SRT", ".ass", ".Ass", ".vtt"])


# 1. Naming is a total function.


@_prop(40)
@given(token=st.text(_PRINTABLE_NON_PATH, min_size=1, max_size=10))
def test_normalize_locale_token_total(token: str) -> None:
    result = normalize_locale_token(token)
    assert isinstance(result, str)
    assert result


@_prop(50)
@given(
    base=st.text(_SAFE_PATH_TEXT, min_size=1, max_size=8),
    ext=_SUBTITLE_EXTENSIONS,
    video_stem=st.text(_SAFE_PATH_TEXT, min_size=1, max_size=8),
    original_language=st.sampled_from([None, "zh", "ja", "en"]),
)
def test_normalized_subtitle_name_is_safe_filename(
    tmp_path: Path,
    base: str,
    ext: str,
    video_stem: str,
    original_language: str | None,
) -> None:
    subtitle = tmp_path / f"S{base}{ext}"
    name, notes = normalized_subtitle_name_with_notes(subtitle, video_stem, original_language)
    assert name
    assert name.endswith(ext.lower())
    assert "/" not in name
    assert "\\" not in name
    assert isinstance(notes, list)


# 2. Explicit regional tokens never collapse to script-general tags.


def _random_case(tag: str) -> object:
    return st.lists(st.booleans(), min_size=len(tag), max_size=len(tag)).map(
        lambda bits: "".join(ch.upper() if bit else ch for ch, bit in zip(tag, bits, strict=True))
    )


_REGIONAL_TAGS = ("zh-tw", "zh-hk", "zh-cn")
_REGIONAL_TOKEN = st.sampled_from(_REGIONAL_TAGS).flatmap(
    lambda tag: st.builds(
        lambda cased, left, right: (tag, f"{left}{cased}{right}"),
        _random_case(tag),
        st.text(alphabet=" \t", max_size=2),
        st.text(alphabet=" \t", max_size=2),
    )
)


@_prop(60)
@given(pair=_REGIONAL_TOKEN)
def test_explicit_regional_never_collapses(pair: tuple[str, str]) -> None:
    expected, token = pair
    assert normalize_locale_token(token) == expected


# 3. Chinese family closure under original_language="zh".


_ZH_FAMILY_TOKENS = (
    "zh-hant",
    "zh-hans",
    "zh-tw",
    "zh-hk",
    "zh-cn",
    "cht",
    "tc",
    "chs",
    "sc",
    "big5",
)
_ZH_CANONICAL = frozenset({"zh-hant", "zh-hans", "zh-tw", "zh-hk", "zh-cn"})
_NON_NATIVE_TOKENS = ("eng", "en", "jpn", "ja", "jp", "fr", "de", "EN-US")


@_prop(50)
@given(tokens=st.lists(st.sampled_from(_ZH_FAMILY_TOKENS), min_size=1, max_size=5))
def test_chinese_family_only_reports_native_only(tokens: list[str]) -> None:
    tag, notes = resolve_subtitle_locale(tokens, original_language="zh")
    assert tag in _ZH_CANONICAL
    assert notes == ["native_only_possible_sdh"]


@_prop(60)
@given(
    zh_tokens=st.lists(st.sampled_from(_ZH_FAMILY_TOKENS), min_size=0, max_size=4),
    other_tokens=st.lists(st.sampled_from(_NON_NATIVE_TOKENS), min_size=1, max_size=2),
)
def test_chinese_family_drops_native_when_alternative_exists(
    zh_tokens: list[str], other_tokens: list[str]
) -> None:
    tag, notes = resolve_subtitle_locale(zh_tokens + other_tokens, original_language="zh")
    assert tag not in _ZH_CANONICAL
    assert isinstance(notes, list)


# 4. Language token is rebuilt rightmost before flags and round-trips.


_LANGUAGE_TOKENS = (
    "zh-tw",
    "ZH-TW",
    "zh-hk",
    "Zh-HK",
    "zh-cn",
    "zh-hant",
    "ZH-HANT",
    "zh-hans",
    "cht",
    "CHT",
    "tc",
    "sc",
    "chs",
    "CHS",
    "big5",
    "eng",
    "ENG",
    "jpn",
    "JP",
    "jp",
    "en",
    "ja",
    "en-us",
    "EN-US",
    "EN",
    "ZZ",
    "chs&cht",
    "CHT&ENG",
)
_EXTRA_SUBTITLE_TOKENS = (
    "forced",
    "FORCED",
    "sdh",
    "signs",
    "cc",
    "hi",
    "sub",
    "subs",
    "foreign",
    "default",
    "1080p",
    "x264",
    "web",
    "Movie",
    "x265",
    "AAC",
)
_VIDEO_STEM_TEXT = st.text(
    st.characters(
        blacklist_categories=("Cc", "Cs", "Cn", "Zl", "Zp"),
        blacklist_characters='/\\:*?"<>|.',
    ),
    min_size=0,
    max_size=8,
).map(lambda suffix: f"Show - 01 {suffix}")


@st.composite
def _subtitle_token_rows(draw: st.DrawFn) -> list[str]:
    langs = draw(st.lists(st.sampled_from(_LANGUAGE_TOKENS), min_size=1, max_size=2))
    extras = draw(st.lists(st.sampled_from(_EXTRA_SUBTITLE_TOKENS), min_size=0, max_size=3))
    split = draw(st.integers(min_value=0, max_value=len(extras)))
    return extras[:split] + langs + extras[split:]


@_prop(60)
@given(
    tokens=_subtitle_token_rows(),
    video_stem=_VIDEO_STEM_TEXT,
    ext=st.sampled_from([".srt", ".SRT", ".ass"]),
    original_language=st.sampled_from([None, "zh", "ja", "en"]),
)
def test_language_token_sits_rightmost_and_round_trips(
    tokens: list[str],
    video_stem: str,
    ext: str,
    original_language: str | None,
) -> None:
    subtitle = Path("staging") / f"{video_stem}.{'.'.join(tokens)}{ext}"
    name, _notes = normalized_subtitle_name_with_notes(subtitle, video_stem, original_language)
    stem_tokens = [token for token in Path(name).stem.split(".") if token]
    while stem_tokens and stem_tokens[-1].lower() in FLAG_TOKENS:
        stem_tokens.pop()
    if any(is_recognized_language_token(token) for token in stem_tokens):
        assert stem_tokens
        last = stem_tokens[-1]
        assert is_recognized_language_token(last), name
        assert normalize_locale_token(last) == last, name


# 5. Mapping range validation is exact and fail-closed on overlap.


def _write_mapping(path: Path, episodes: list[dict[str, object]]) -> Path:
    payload = {"series": {"title": "Show"}, "episodes": episodes}
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


@_prop(60)
@given(
    specs=st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=3),
            st.integers(min_value=0, max_value=8),
            st.integers(min_value=0, max_value=3),
        ),
        min_size=1,
        max_size=5,
    )
)
def test_mapping_accepted_ranges_never_overlap(
    tmp_path: Path, specs: list[tuple[int, int, int]]
) -> None:
    episodes: list[dict[str, object]] = []
    for index, (season, episode, span) in enumerate(specs):
        entry: dict[str, object] = {
            "file": f"Show - {index:02d}.mkv",
            "season": season,
            "episode": episode,
            "title": f"Episode {index}",
        }
        if span:
            entry["episode_end"] = episode + span
        episodes.append(entry)
    path = _write_mapping(tmp_path / "episode-map.json", episodes)
    try:
        episode_map = load(path)
    except MappingError:
        return
    by_season: dict[int, list[tuple[int, int]]] = {}
    for episode in episode_map.episodes:
        end = episode.episode if episode.episode_end is None else episode.episode_end
        by_season.setdefault(episode.season, []).append((episode.episode, end))
    for ranges in by_season.values():
        ranges.sort()
        for (_start_a, end_a), (start_b, _end_b) in zip(ranges, ranges[1:], strict=False):
            assert start_b > end_a


@_prop(30)
@given(
    season=st.integers(min_value=0, max_value=3),
    start=st.integers(min_value=0, max_value=20),
    width=st.integers(min_value=1, max_value=5),
    extra=st.integers(min_value=0, max_value=3),
)
def test_mapping_forced_overlap_is_rejected(
    tmp_path: Path, season: int, start: int, width: int, extra: int
) -> None:
    episodes: list[dict[str, object]] = [
        {
            "file": "Show - 01.mkv",
            "season": season,
            "episode": start,
            "episode_end": start + width,
            "title": "Batch one",
        },
        {
            "file": "Show - 02.mkv",
            "season": season,
            "episode": start + 1,
            "episode_end": start + 1 + extra,
            "title": "Batch two",
        },
    ]
    path = _write_mapping(tmp_path / "episode-map.json", episodes)
    with pytest.raises(MappingError, match="overlap"):
        load(path)


# 6. folder_name_error is total and fails closed.


_DEVICE_NAMES = (
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
)
_DEVICE_NAME_SET = frozenset(_DEVICE_NAMES)
_BAD_CHARS = ("/", "\\", "<", ">", ":", '"', "|", "?", "*", "\x00")
_LETTER_TEXT = st.text(string.ascii_letters + string.digits, min_size=0, max_size=5)
_SAFE_FOLDER_BODY = st.text(
    string.ascii_letters + string.digits + " ()-" + "電影天地", min_size=0, max_size=20
)


@_prop(40)
@given(
    prefix=_LETTER_TEXT,
    bad=st.sampled_from(_BAD_CHARS),
    suffix=_LETTER_TEXT,
)
def test_folder_name_error_rejects_separator_and_reserved_chars(
    prefix: str, bad: str, suffix: str
) -> None:
    error = folder_name_error(f"{prefix}{bad}{suffix}")
    assert isinstance(error, str)


@_prop(40)
@given(
    base=st.text(string.ascii_letters + string.digits + " ()-", min_size=1, max_size=8),
    tail=st.sampled_from([".", " ", "..", " .", ". ", "  "]),
)
def test_folder_name_error_rejects_trailing_dot_or_space(base: str, tail: str) -> None:
    error = folder_name_error(f"{base}{tail}")
    assert isinstance(error, str)


@_prop(20)
@given(name=st.sampled_from([".", ".."]))
def test_folder_name_error_rejects_dot_names(name: str) -> None:
    error = folder_name_error(name)
    assert isinstance(error, str)


@_prop(40)
@given(
    device=st.sampled_from(_DEVICE_NAMES),
    transform=st.sampled_from([str.lower, str.upper, str.capitalize]),
    extension=st.sampled_from(["", ".txt", ".mkv", ".srt", ".part"]),
)
def test_folder_name_error_rejects_device_names(
    device: str, transform: object, extension: str
) -> None:
    name = f"{transform(device)}{extension}"  # type: ignore[operator]
    error = folder_name_error(name)
    assert isinstance(error, str)


@_prop(50)
@given(body=_SAFE_FOLDER_BODY)
def test_folder_name_error_accepts_safe_names(body: str) -> None:
    assert folder_name_error(f"Movie {body} x") is None


@_prop(50)
@given(
    name=st.text(
        st.characters(blacklist_categories=("Cs",)),
        min_size=0,
        max_size=15,
    )
)
def test_folder_name_error_is_total(name: str) -> None:
    error = folder_name_error(name)
    assert error is None or isinstance(error, str)
    if error is None:
        assert name.strip()
        assert name not in {".", ".."}
        assert name == name.rstrip(" .")
        assert "\x00" not in name
        assert not any(char in '<>:"|?*/\\' for char in name)
        assert name.split(".")[0].upper() not in _DEVICE_NAME_SET


# 7. Subtitle rename plans are all-or-nothing and collision-free.


_NAME_TOKEN = st.text(
    alphabet=string.ascii_letters + string.digits + "-_",
    min_size=1,
    max_size=8,
)


@st.composite
def _rename_scenarios(
    draw: st.DrawFn,
) -> tuple[list[str], list[dict[str, str]]]:
    count = draw(st.integers(min_value=0, max_value=4))
    tokens: list[str] = []
    for _ in range(count):
        token = draw(_NAME_TOKEN)
        if token.casefold() not in {existing.casefold() for existing in tokens}:
            tokens.append(token)
    sources = [f"s{token}.srt" for token in tokens]
    entries: list[dict[str, str]] = []
    for source in sources:
        if not draw(st.booleans()):
            continue
        if tokens and draw(st.booleans()):
            base = draw(st.sampled_from(tokens))
            destination_token = base.upper() if draw(st.booleans()) else base
        else:
            destination_token = draw(_NAME_TOKEN)
        entries.append({"file": source, "to": f"s{destination_token}.srt"})
    if draw(st.booleans()):
        entries.append({"file": "missing.srt", "to": "Missing.srt"})
    if draw(st.booleans()):
        entries.append({"file": "../escape.srt", "to": "Escape.srt"})
    if draw(st.booleans()):
        entries.append(
            {
                "file": sources[0] if sources else "missing.srt",
                "to": "a.eng.b.srt",
            }
        )
    return sources, entries


def _snapshot(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@_prop(40)
@given(scenario=_rename_scenarios())
def test_resolve_plan_safety(
    tmp_path: Path,
    scenario: tuple[list[str], list[dict[str, str]]],
) -> None:
    sources, entries = scenario
    with tempfile.TemporaryDirectory(dir=tmp_path) as tmp:
        staging = Path(tmp) / "staging"
        staging.mkdir()
        for index, source in enumerate(sources):
            (staging / source).write_bytes(f"content-{index}".encode())
        before = _snapshot(staging)
        result = apply_subtitle_renames(staging, entries)
        errors = result["errors"]
        renamed = result["renamed"]
        assert isinstance(errors, list)
        assert isinstance(renamed, list)
        after = _snapshot(staging)

        if errors:
            assert renamed == []
            assert after == before
            return

        assert errors == []
        assert len(renamed) == len(entries)
        destination_keys: set[tuple[str, str]] = set()
        pre_folded = {key.casefold() for key in before}
        before_by_folded = {key.casefold(): key for key in before}
        for entry in renamed:
            assert isinstance(entry, dict)
            source = Path(entry["source"])
            destination = Path(entry["destination"])
            assert destination.is_file()
            relative = destination.relative_to(staging.resolve())
            key = (str(relative.parent).casefold(), relative.name.casefold())
            assert key not in destination_keys
            destination_keys.add(key)
            if relative.name.casefold() in pre_folded:
                assert relative.name.casefold() == source.name.casefold()
            assert destination.read_bytes() == before[before_by_folded[source.name.casefold()]]
        assert sorted(after.values()) == sorted(before.values())
        assert len({key.casefold() for key in after}) == len(after)
