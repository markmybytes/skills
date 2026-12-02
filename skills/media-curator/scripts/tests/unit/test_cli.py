"""CLI smoke and command tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import media_curator.cli as cli
from media_curator import __version__
from media_curator.cli import main
from media_curator.services.qbittorrent import TorrentStatus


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


def test_organize_movie_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "download"
    source.mkdir()
    (source / "Movie.mkv").write_bytes(b"video")
    (source / "poster.jpg").write_bytes(b"art")
    library = tmp_path / "movies"

    assert (
        main(
            [
                "organize-movie",
                str(source),
                str(library),
                "--folder-name",
                "Movie (2026)",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert (library / "Movie (2026)" / "Movie.mkv").exists()
    assert (library / "Movie (2026)" / "poster.jpg").exists()


def test_verify_movie_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    movie = tmp_path / "Movie (2026)"
    movie.mkdir()
    (movie / "Movie.mkv").touch()
    extra = movie / "EXTRA"
    extra.mkdir()
    (extra / "trailer.mkv").touch()

    assert main(["verify-movie", str(tmp_path), "--folder-name", "Movie (2026)"]) == 0
    assert json.loads(capsys.readouterr().out)["errors"] == []

    assert main(["verify-movie", str(tmp_path), "--folder-name", "../escape"]) == 1
    assert "Invalid movie folder name" in json.loads(capsys.readouterr().out)["errors"][0]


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


def test_qbit_list_requires_url(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("QBIT_URL", raising=False)

    assert main(["qbit-list"]) == 1
    assert "QBIT_URL" in json.loads(capsys.readouterr().out)["errors"][0]


def test_qbit_list_requires_api_key(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QBIT_URL", "http://localhost:8080")
    monkeypatch.delenv("QBIT_API_KEY", raising=False)

    assert main(["qbit-list"]) == 1
    assert "QBIT_API_KEY" in json.loads(capsys.readouterr().out)["errors"][0]


def test_qbit_list_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeClient:
        def torrents(self, hashes: list[str] | None = None) -> list[TorrentStatus]:
            return [
                TorrentStatus(
                    hash="abc",
                    name="Release",
                    state="uploading",
                    progress=1.0,
                    completion_on=123,
                    content_path=str(tmp_path),
                    size=456,
                )
            ]

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())

    assert main(["qbit-list"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["torrents"][0]["complete"] is True
    assert payload["torrents"][0]["hash"] == "abc"


def test_qbit_export_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "release.torrent"

    class FakeClient:
        def export_torrent(self, torrent_hash: str, output: Path) -> None:
            output.write_bytes(f"torrent:{torrent_hash}".encode())

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())

    assert main(["qbit-export", "abc", str(destination)]) == 0

    assert destination.read_bytes() == b"torrent:abc"
    assert json.loads(capsys.readouterr().out)["hash"] == "abc"


def test_subtitles_command_reports_unpaired(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    subs = staging / "subs"
    subs.mkdir(parents=True)
    (staging / "Show - 01.mkv").touch()
    (subs / "Show - 01.cht.srt").write_text("subtitle", encoding="utf-8")
    (subs / "orphan.srt").write_text("orphan", encoding="utf-8")
    candidate = tmp_path / "candidate"
    video = candidate / "Show (2026) [tmdbid-123]" / "Season 01" / "Show - 01.mkv"
    video.parent.mkdir(parents=True)
    video.touch()
    mapping = tmp_path / "episode-map.json"
    mapping.write_text(
        json.dumps(
            {
                "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
                "episodes": [
                    {
                        "file": "Show - 01.mkv",
                        "season": 1,
                        "episode": 1,
                        "title": "One",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    assert main(["subtitles", str(staging), str(candidate), "--mapping", str(mapping)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert len(payload["placed"]) == 1
    assert [Path(path).name for path in payload["unpaired"]] == ["orphan.srt"]


def test_status_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    campaign = tmp_path / "campaign.json"
    campaign.write_text(
        json.dumps(
            {
                "campaign_id": "campaign-1",
                "stage": "organize",
                "media_root": str(tmp_path),
            }
        ),
        encoding="utf-8",
    )

    assert main(["status", "--campaign", str(campaign)]) == 0
    assert json.loads(capsys.readouterr().out)["stage"] == "organize"


def test_stage_command_updates_campaign(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "download"
    source.mkdir()
    (source / "episode.mkv").write_bytes(b"video")
    staging = tmp_path / "staging"
    campaign = tmp_path / "campaign.json"
    campaign.write_text(
        json.dumps(
            {
                "campaign_id": "campaign-1",
                "stage": "download",
                "media_root": str(tmp_path),
            }
        ),
        encoding="utf-8",
    )

    assert main(["stage", "--source", str(source), "--staging", str(staging)]) == 0
    capsys.readouterr()
    assert (staging / "episode.mkv").read_bytes() == b"video"
    assert (source / "episode.mkv").exists()

    assert (
        main(
            [
                "stage",
                "--source",
                str(source),
                "--staging",
                str(staging),
                "--campaign",
                str(campaign),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert json.loads(campaign.read_text(encoding="utf-8"))["stage"] == "stage"
