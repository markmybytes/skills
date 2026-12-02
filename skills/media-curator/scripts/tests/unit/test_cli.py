"""CLI smoke and command tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from media_curator import __version__
from media_curator.cli import main


def test_no_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: media-curator" in capsys.readouterr().out


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    assert exc_info.value.code == 0
    assert capsys.readouterr().out.strip() == __version__


def test_inventory_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "episode.mkv").touch()
    (tmp_path / "unknown.bin").touch()

    assert main(["inventory", str(tmp_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    roles = {item["path"]: item["role"] for item in payload["files"]}
    assert roles == {"episode.mkv": "video", "unknown.bin": "unknown"}


def test_nfo_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    video = tmp_path / "Show - 01.mkv"
    video.touch()
    mapping = tmp_path / "episode-map.json"
    mapping.write_text(
        json.dumps(
            {
                "series": {"title": "Show"},
                "episodes": [
                    {
                        "file": video.name,
                        "season": 0,
                        "episode": 2,
                        "title": "Special",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    assert main(["nfo", str(tmp_path), "--mapping", str(mapping)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert video.with_suffix(".nfo").exists()


def test_organize_dry_run_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "downloads"
    output = tmp_path / "library"
    source.mkdir()
    (source / "Show - 01.mkv").touch()
    mapping = tmp_path / "episode-map.json"
    mapping.write_text(
        json.dumps(
            {
                "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
                "episodes": [
                    {
                        "file": "Show - 01.mkv",
                        "season": 2,
                        "episode": 3,
                        "title": "Episode",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    assert (
        main(
            [
                "organize",
                str(source),
                str(output),
                "--mapping",
                str(mapping),
                "--dry-run",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    destination = Path(payload["files_placed"][0]["destination"])
    assert payload["errors"] == []
    assert destination.parts[-2:] == ("Season 02", "Show - 01.mkv")
    assert not output.exists()


def test_verify_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "downloads"
    library = tmp_path / "library"
    source.mkdir()
    (source / "Show - 01.mkv").touch()
    mapping = tmp_path / "episode-map.json"
    mapping.write_text(
        json.dumps(
            {
                "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
                "episodes": [
                    {
                        "file": "Show - 01.mkv",
                        "season": 2,
                        "episode": 3,
                        "title": "Episode",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert main(["organize", str(source), str(library), "--mapping", str(mapping)]) == 0
    capsys.readouterr()

    assert main(["verify", str(library), "--mapping", str(mapping)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert len(payload["checked"]) == 1
