"""CLI tests for the subtitle rename-plan resolver (D18)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import media_curator.config as config
from media_curator.cli import main

_MC_ENV = (
    "MC_QBIT_URL",
    "MC_QBIT_API_KEY",
    "MC_QBIT_AUTH",
    "MC_QBIT_USER",
    "MC_QBIT_PASSWORD",
    "MC_QBIT_PROXY_USER",
    "MC_QBIT_PROXY_PASSWORD",
    "MC_NOTION_TOKEN",
    "MC_NOTION_DATA_SOURCE_ID",
    "MC_RUNTIME_ROOT",
)


@pytest.fixture(autouse=True)
def _isolated_media_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate env and config.json from the developer's real host setup."""
    for name in _MC_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        config, "config_path", lambda: tmp_path / "home" / "media-curator" / "config.json"
    )


def _plan_file(tmp_path: Path, renames: Any) -> Path:
    path = tmp_path / "rename-plan.json"
    path.write_text(json.dumps({"renames": renames}), encoding="utf-8")
    return path


def _run(staging: Path, plan: Path, *extra: str) -> int:
    return main(["task", "subtitles", "resolve", str(staging), "--plan", str(plan), *extra])


def test_resolve_happy_rename(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    source = staging / "Movie.cht.srt"
    source.write_text("sub", encoding="utf-8")
    plan = _plan_file(tmp_path, [{"file": "Movie.cht.srt", "to": "Movie.zh-hant.srt"}])

    assert _run(staging, plan) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["planned"] == 1
    assert payload["errors"] == []
    assert payload["renamed"] == [
        {
            "source": str(source.resolve()),
            "destination": str((staging / "Movie.zh-hant.srt").resolve()),
        }
    ]
    assert not source.exists()
    assert (staging / "Movie.zh-hant.srt").is_file()


def test_resolve_sibling_collision_moves_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    source = staging / "a.srt"
    source.write_text("a", encoding="utf-8")
    other = staging / "b.srt"
    other.write_text("b", encoding="utf-8")
    plan = _plan_file(tmp_path, [{"file": "a.srt", "to": "B.SRT"}])

    assert _run(staging, plan) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["renamed"] == []
    assert payload["errors"]
    assert source.is_file()
    assert other.read_text(encoding="utf-8") == "b"


def test_resolve_batch_duplicate_target_moves_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "a.srt").write_text("a", encoding="utf-8")
    (staging / "b.srt").write_text("b", encoding="utf-8")
    plan = _plan_file(
        tmp_path,
        [
            {"file": "a.srt", "to": "x.srt"},
            {"file": "b.srt", "to": "X.SRT"},
        ],
    )

    assert _run(staging, plan) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["renamed"] == []
    assert payload["errors"]
    assert (staging / "a.srt").is_file()
    assert (staging / "b.srt").is_file()
    assert not (staging / "x.srt").exists()


@pytest.mark.parametrize(
    ("entry", "setup_outside"),
    [
        ({"file": "../x.srt", "to": "y.srt"}, True),
        ({"file": "a.srt", "to": "sub/y.srt"}, False),
        ({"file": "a.srt", "to": "sub\\y.srt"}, False),
    ],
)
def test_resolve_escape_attempts_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    entry: dict[str, str],
    setup_outside: bool,
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "a.srt").write_text("a", encoding="utf-8")
    if setup_outside:
        (tmp_path / "x.srt").write_text("outside", encoding="utf-8")
    plan = _plan_file(tmp_path, [entry])

    assert _run(staging, plan) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["renamed"] == []
    assert payload["errors"]
    assert (staging / "a.srt").is_file()


def test_resolve_dry_run_zero_writes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    source = staging / "a.srt"
    source.write_text("a", encoding="utf-8")
    plan = _plan_file(tmp_path, [{"file": "a.srt", "to": "b.srt"}])

    assert _run(staging, plan, "--dry-run") == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["planned"] == 1
    assert payload["errors"] == []
    assert payload["renamed"][0]["destination"] == str((staging / "b.srt").resolve())
    assert source.is_file()
    assert not (staging / "b.srt").exists()


def test_resolve_invalid_json_plan_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    plan = tmp_path / "rename-plan.json"
    plan.write_text("{not json", encoding="utf-8")

    assert _run(staging, plan) == 1
    assert json.loads(capsys.readouterr().out)["errors"]


def test_resolve_missing_plan_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()

    assert _run(staging, tmp_path / "absent.json") == 1
    assert json.loads(capsys.readouterr().out)["errors"]


def test_resolve_accepts_language_rightmost_before_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    source = staging / "Movie.chs.1080p.srt"
    source.write_text("sub", encoding="utf-8")
    plan = _plan_file(
        tmp_path, [{"file": "Movie.chs.1080p.srt", "to": "Movie.1080p.zh-hans.forced.srt"}]
    )

    assert _run(staging, plan) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert (staging / "Movie.1080p.zh-hans.forced.srt").is_file()
    assert not source.exists()


def test_resolve_rejects_language_not_rightmost(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    source = staging / "Movie.chs.1080p.srt"
    source.write_text("sub", encoding="utf-8")
    plan = _plan_file(tmp_path, [{"file": "Movie.chs.1080p.srt", "to": "Movie.zh-hans.1080p.srt"}])

    assert _run(staging, plan) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["renamed"] == []
    assert payload["errors"] == [
        "renames[0].language token must sit rightmost before flags: Movie.zh-hans.1080p.srt"
    ]
    assert source.is_file()
    assert not (staging / "Movie.zh-hans.1080p.srt").exists()
