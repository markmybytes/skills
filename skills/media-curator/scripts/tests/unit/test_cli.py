"""CLI smoke and command tests."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

import media_curator.cli as cli
from media_curator import __version__
from media_curator.cli import main
from media_curator.features.nfo.api import MappedNFOResult
from media_curator.features.organize.mapped import MappedOrganizeResult
from media_curator.features.organize.movie import MovieOrganizeResult
from media_curator.features.replace import ReplaceResult
from media_curator.features.subtitles.mapped import MappedSubtitleResult
from media_curator.services.qbittorrent import TorrentStatus
from media_curator.verification import VerificationResult

_REAL_DOTENV_PATHS = cli._dotenv_paths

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
    "MC_QBIT_MOUNT",
)


@pytest.fixture(autouse=True)
def _isolated_media_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disable dotenv loading so tests do not read the developer's real .env."""
    for name in _MC_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli, "_dotenv_paths", lambda: [])


def _allow_cwd_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opt one test into loading ``.env`` from the current directory."""
    monkeypatch.setattr(cli, "_dotenv_paths", lambda: [Path.cwd() / ".env"])


def test_no_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: media-curator" in capsys.readouterr().out


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    assert exc_info.value.code == 0
    assert capsys.readouterr().out.strip() == __version__


def test_env_file_loads_variables(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _allow_cwd_dotenv(monkeypatch)
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("MC_QBIT_URL=http://localhost:8080\n", encoding="utf-8")

    assert main([]) == 0
    capsys.readouterr()

    assert os.environ["MC_QBIT_URL"] == "http://localhost:8080"


def test_env_file_real_environment_wins(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _allow_cwd_dotenv(monkeypatch)
    monkeypatch.setattr(os, "environ", {"MC_QBIT_URL": "real"})
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("MC_QBIT_URL=file\n", encoding="utf-8")

    assert main([]) == 0
    capsys.readouterr()

    assert os.environ["MC_QBIT_URL"] == "real"


def test_env_file_missing_is_a_no_op(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)

    assert main([]) == 0
    assert "usage: media-curator" in capsys.readouterr().out
    assert "MC_QBIT_URL" not in os.environ


def test_env_file_falls_back_to_project_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "media_curator.cli._dotenv_paths",
        lambda: [tmp_path / ".env", project_root / ".env"],
    )
    (project_root / ".env").write_text("MC_QBIT_URL=http://fallback:8080\n", encoding="utf-8")

    assert main([]) == 0
    capsys.readouterr()

    assert os.environ["MC_QBIT_URL"] == "http://fallback:8080"


def test_env_candidates_never_touch_the_skill_package(monkeypatch: pytest.MonkeyPatch) -> None:
    """D25: upgrades replace the package, so no fixed-path candidate lives in it."""
    monkeypatch.setattr(os, "environ", {"MC_RUNTIME_ROOT": "Z:/media"})
    monkeypatch.setattr(cli, "_dotenv_paths", _REAL_DOTENV_PATHS)
    package_root = Path(cli.__file__).resolve().parent.parent
    fixed = [p for p in cli._dotenv_paths() if p.is_absolute()]
    for path in fixed:
        assert not path.resolve().is_relative_to(package_root), path


def test_env_precedence_mc_env_file_wins(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    explicit = tmp_path / "explicit.env"
    explicit.write_text("MC_QBIT_URL=http://explicit:8080\n", encoding="utf-8")
    monkeypatch.setattr(cli, "_dotenv_paths", _REAL_DOTENV_PATHS)
    monkeypatch.setattr(os, "environ", {"MC_ENV_FILE": str(explicit)})
    monkeypatch.chdir(tmp_path)

    assert main([]) == 0
    capsys.readouterr()

    assert os.environ["MC_QBIT_URL"] == "http://explicit:8080"


def test_env_precedence_runtime_root_after_cwd(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    share = tmp_path / "share"
    (share / ".media-curator").mkdir(parents=True)
    (share / ".media-curator" / ".env").write_text(
        "MC_QBIT_URL=http://share:8080\n", encoding="utf-8"
    )
    monkeypatch.setattr(cli, "_dotenv_paths", _REAL_DOTENV_PATHS)
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)

    assert main([]) == 0
    capsys.readouterr()

    assert "MC_QBIT_URL" not in os.environ

    monkeypatch.setattr(os, "environ", {"MC_RUNTIME_ROOT": str(share)})
    assert main([]) == 0
    capsys.readouterr()
    assert os.environ["MC_QBIT_URL"] == "http://share:8080"


def test_env_home_file_sets_runtime_root_for_share_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home" / "media-curator" / ".env"
    home.parent.mkdir(parents=True)
    share = tmp_path / "share"
    (share / ".media-curator").mkdir(parents=True)
    home.write_text(
        f"MC_RUNTIME_ROOT={share}\nMC_QBIT_URL=http://home:8080\n",
        encoding="utf-8",
    )
    (share / ".media-curator" / ".env").write_text(
        "MC_QBIT_URL=http://share:8080\nMC_NOTION_TOKEN=share-token\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cli, "_dotenv_paths", _REAL_DOTENV_PATHS)
    monkeypatch.setattr(cli.init_mod, "home_env_path", lambda: home)
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)

    assert main([]) == 0
    capsys.readouterr()

    assert os.environ["MC_RUNTIME_ROOT"] == str(share)
    assert os.environ["MC_QBIT_URL"] == "http://home:8080"
    assert os.environ["MC_NOTION_TOKEN"] == "share-token"


def test_env_file_parses_quoted_values(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _allow_cwd_dotenv(monkeypatch)
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        'MC_NOTION_TOKEN="token with spaces"\n'
        "export MC_RUNTIME_ROOT='/tmp/job'\n"
        "MC_QBIT_API_KEY=plain\n",
        encoding="utf-8",
    )

    assert main([]) == 0
    capsys.readouterr()

    assert os.environ["MC_NOTION_TOKEN"] == "token with spaces"
    assert os.environ["MC_RUNTIME_ROOT"] == "/tmp/job"
    assert os.environ["MC_QBIT_API_KEY"] == "plain"


def test_env_file_unreadable_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _allow_cwd_dotenv(monkeypatch)
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").mkdir()

    assert main([]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert ".env" in payload["errors"][0]


def test_env_file_does_not_change_existing_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _allow_cwd_dotenv(monkeypatch)
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("MC_QBIT_URL=http://localhost:8080\n", encoding="utf-8")
    (tmp_path / "episode.mkv").touch()

    assert main(["inventory", str(tmp_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    roles = {item["path"]: item["role"] for item in payload["files"]}
    assert roles["episode.mkv"] == "video"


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

    assert (
        main(
            [
                "task",
                "nfo",
                str(tmp_path),
                "--mapping",
                str(mapping),
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert video.with_suffix(".nfo").exists()


def _nfo_fixture(
    tmp_path: Path, *, preexisting_nfo: bool = False, verify_status: str | None = "passed"
) -> tuple[Path, Path]:
    video = tmp_path / "Show - 01.mkv"
    video.write_bytes(b"video")
    if preexisting_nfo:
        video.with_suffix(".nfo").write_text("old", encoding="utf-8")
    mapping = tmp_path / "episode-map.json"
    mapping.write_text(
        json.dumps(
            {
                "series": {"title": "Show"},
                "episodes": [{"file": video.name, "season": 1, "episode": 1, "title": "One"}],
            }
        ),
        encoding="utf-8",
    )
    fields: dict[str, Any] = {"stage": "verify"}
    if verify_status is not None:
        fields["verify_status"] = verify_status
    return mapping, _job_file(tmp_path, **fields)


@pytest.mark.parametrize(
    ("force", "preexisting_nfo"),
    [(False, False), (True, True)],
    ids=["created", "forced-update"],
)
def test_nfo_rewrite_clears_passed_verify(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    force: bool,
    preexisting_nfo: bool,
) -> None:
    mapping, job_path = _nfo_fixture(tmp_path, preexisting_nfo=preexisting_nfo)
    argv = ["task", "nfo", str(tmp_path), "--mapping", str(mapping), "--job", str(job_path)]
    if force:
        argv.append("--force")

    assert main(argv) == 0

    payload = json.loads(capsys.readouterr().out)
    assert "NFO rewritten — re-verify required before deploy" in payload["messages"]
    state = _state(job_path)
    assert state["verify_status"] is None
    assert state["nfo_status"] == "complete"


def test_nfo_dry_run_reports_planned_verify_clear(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mapping, job_path = _nfo_fixture(tmp_path)

    assert (
        main(
            [
                "task",
                "nfo",
                str(tmp_path),
                "--mapping",
                str(mapping),
                "--job",
                str(job_path),
                "--dry-run",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["planned"] == {"clear_verify_status": True}
    assert "NFO rewritten — re-verify required before deploy" in payload["messages"]
    assert _state(job_path)["verify_status"] == "passed"


def test_nfo_no_rewrite_leaves_verify_untouched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mapping, job_path = _nfo_fixture(tmp_path, preexisting_nfo=True)

    assert (
        main(["task", "nfo", str(tmp_path), "--mapping", str(mapping), "--job", str(job_path)]) == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["skipped"]
    assert "messages" not in payload
    assert "planned" not in payload
    assert _state(job_path)["verify_status"] == "passed"


def test_nfo_force_help_text(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["task", "nfo", "--help"])

    assert exc_info.value.code == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "Overwrite existing NFO files" in out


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
                "task",
                "organize",
                "series",
                str(source),
                str(output),
                "--mapping",
                str(mapping),
                "--job",
                str(_job_file(tmp_path)),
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
                "task",
                "organize",
                "movie",
                str(source),
                str(library),
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(_job_file(tmp_path)),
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

    assert (
        main(
            [
                "task",
                "verify",
                "movie",
                str(tmp_path),
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(_job_file(tmp_path, stage="organize")),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["errors"] == []

    assert (
        main(
            [
                "task",
                "verify",
                "movie",
                str(tmp_path),
                "--folder-name",
                "../escape",
                "--job",
                str(_job_file(tmp_path, stage="organize")),
            ]
        )
        == 1
    )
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
    job = _job_file(tmp_path)
    assert (
        main(
            [
                "task",
                "organize",
                "series",
                str(source),
                str(library),
                "--mapping",
                str(mapping),
                "--job",
                str(job),
            ]
        )
        == 0
    )
    capsys.readouterr()
    candidate = library / "Show (2026) [tmdbid-123]"

    assert (
        main(
            [
                "task",
                "verify",
                "series",
                str(candidate),
                "--mapping",
                str(mapping),
                "--job",
                str(job),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert len(payload["checked"]) == 1


def test_qbit_list_requires_url(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MC_QBIT_URL", raising=False)

    assert main(["qbittorrent", "list"]) == 1
    assert "MC_QBIT_URL" in json.loads(capsys.readouterr().out)["errors"][0]


def test_qbit_client_without_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.delenv("MC_QBIT_API_KEY", raising=False)

    config = cli._qbit_client().config
    assert config.api_key is None
    assert config.app_auth == "none"


def test_qbit_client_blank_api_key_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_API_KEY", "")

    config = cli._qbit_client().config
    assert config.api_key is None
    assert config.app_auth == "none"


def test_qbit_client_passes_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_API_KEY", "qbt_test_key")

    config = cli._qbit_client().config
    assert config.api_key == "qbt_test_key"
    assert config.app_auth == "bearer"


def test_qbit_client_cookie_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_USER", "admin")
    monkeypatch.setenv("MC_QBIT_PASSWORD", "s3cret")

    config = cli._qbit_client().config
    assert config.app_auth == "cookie"
    assert (config.username, config.password) == ("admin", "s3cret")


def test_qbit_client_proxy_basic_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_PROXY_USER", "edge")
    monkeypatch.setenv("MC_QBIT_PROXY_PASSWORD", "pw")

    config = cli._qbit_client().config
    assert (config.proxy_user, config.proxy_password) == ("edge", "pw")
    assert config.app_auth == "none"


def test_qbit_client_blank_proxy_values_are_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_PROXY_USER", "")
    monkeypatch.setenv("MC_QBIT_PROXY_PASSWORD", "")

    config = cli._qbit_client().config
    assert config.proxy_user is None
    assert config.proxy_password is None


def test_qbit_client_explicit_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_AUTH", "cookie")
    monkeypatch.setenv("MC_QBIT_USER", "admin")
    monkeypatch.setenv("MC_QBIT_PASSWORD", "s3cret")

    assert cli._qbit_client().config.app_auth == "cookie"


def test_qbit_client_rejects_invalid_mode(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_AUTH", "digest")

    assert main(["qbittorrent", "list"]) == 1
    assert "MC_QBIT_AUTH" in json.loads(capsys.readouterr().out)["errors"][0]


def test_qbit_client_rejects_partial_proxy_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_PROXY_USER", "edge")

    assert main(["qbittorrent", "list"]) == 1
    assert "MC_QBIT_PROXY_PASSWORD" in json.loads(capsys.readouterr().out)["errors"][0]


def test_qbit_client_rejects_proxy_basic_with_bearer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_PROXY_USER", "edge")
    monkeypatch.setenv("MC_QBIT_PROXY_PASSWORD", "pw")
    monkeypatch.setenv("MC_QBIT_API_KEY", "qbt_test_key")

    assert main(["qbittorrent", "list"]) == 1
    errors = json.loads(capsys.readouterr().out)["errors"]
    assert "Authorization header" in errors[0]


def test_qbit_client_rejects_cookie_without_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setenv("MC_QBIT_USER", "admin")

    assert main(["qbittorrent", "list"]) == 1
    assert "MC_QBIT_PASSWORD" in json.loads(capsys.readouterr().out)["errors"][0]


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
                    save_path="/downloads",
                )
            ]

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())

    assert main(["qbittorrent", "list"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["torrents"][0]["complete"] is True
    assert payload["torrents"][0]["hash"] == "abc"
    assert payload["torrents"][0]["save_path"] == "/downloads"


def test_qbit_export_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "release.torrent"

    class FakeClient:
        def export_torrent(self, torrent_hash: str, output: Path) -> None:
            output.write_bytes(f"torrent:{torrent_hash}".encode())

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())

    assert main(["qbittorrent", "export", "abc", str(destination)]) == 0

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

    assert (
        main(
            [
                "task",
                "subtitles",
                "series",
                str(staging),
                str(candidate),
                "--mapping",
                str(mapping),
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 1
    )

    payload = json.loads(capsys.readouterr().out)
    assert len(payload["placed"]) == 1
    assert [Path(path).name for path in payload["unpaired"]] == ["orphan.srt"]


def test_subtitles_command_reports_collisions_and_notes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "staging" / "subs" / "Show - 01.cht.srt"
    result = MappedSubtitleResult(
        placed=[],
        errors=[],
        subtitle_collisions=[
            {
                "video": tmp_path / "candidate" / "Show - 01.mkv",
                "sources": [source],
                "normalized": "Show - 01.zh-hant.srt",
            }
        ],
        subtitle_locale_notes=[
            {"video": tmp_path / "candidate" / "Show - 01.mkv", "note": "native_only_possible_sdh"}
        ],
    )
    monkeypatch.setattr(cli, "place_staged_subtitles", lambda *_a, **_kw: result)
    mapping = tmp_path / "episode-map.json"
    mapping.write_text(
        json.dumps(
            {
                "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
                "episodes": [{"file": "Show - 01.mkv", "season": 1, "episode": 1, "title": "One"}],
            }
        ),
        encoding="utf-8",
    )

    assert (
        main(
            [
                "task",
                "subtitles",
                "series",
                str(tmp_path / "staging"),
                str(tmp_path / "candidate"),
                "--mapping",
                str(mapping),
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["subtitle_collisions"] == [
        {
            "video": str(tmp_path / "candidate" / "Show - 01.mkv"),
            "sources": [str(source)],
            "normalized": "Show - 01.zh-hant.srt",
        }
    ]
    assert payload["subtitle_locale_notes"] == [
        {
            "video": str(tmp_path / "candidate" / "Show - 01.mkv"),
            "note": "native_only_possible_sdh",
        }
    ]


def test_subtitles_movie_reports_collisions_and_notes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "Movie.cht.srt"
    result = MappedSubtitleResult(
        placed=[],
        errors=[],
        subtitle_collisions=[
            {
                "video": tmp_path / "library" / "Movie (2026)" / "Movie.mkv",
                "sources": [source],
                "normalized": "Movie.zh-hant.srt",
            }
        ],
        subtitle_locale_notes=[
            {
                "video": tmp_path / "library" / "Movie (2026)" / "Movie.mkv",
                "note": "ambiguous_multi_language",
            }
        ],
    )
    _patch_movie_subtitles(monkeypatch, result)

    assert (
        main(
            [
                "task",
                "subtitles",
                "movie",
                str(tmp_path / "staging"),
                str(tmp_path / "library"),
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["subtitle_collisions"][0]["normalized"] == "Movie.zh-hant.srt"
    assert payload["subtitle_locale_notes"][0]["note"] == "ambiguous_multi_language"


def _patch_status_api(
    monkeypatch: pytest.MonkeyPatch,
    *,
    mismatches: tuple[str, ...] = (),
    errors: tuple[str, ...] = (),
) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    class FakeReport:
        def to_dict(self) -> dict[str, Any]:
            return {
                "notion_rows": [],
                "torrents": [],
                "jobs": [],
                "mismatches": list(mismatches),
                "warnings": [],
                "errors": list(errors),
            }

    def collect_status(**kwargs: Any) -> FakeReport:
        captured.update(kwargs)
        return FakeReport()

    monkeypatch.setattr(cli, "collect_status", collect_status)
    monkeypatch.setattr(cli, "normalize_notion_page", lambda page: {"page_id": page["id"]})
    return captured


def test_status_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    monkeypatch.setattr(cli, "_qbit_client", lambda: object())
    captured = _patch_status_api(monkeypatch)
    job = tmp_path / "job.json"

    assert main(["status", "--job", str(job)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert payload["warnings"] == []
    assert captured["job_path"] == job
    assert captured["runtime_root"] is None
    assert captured["data_source_id"] == "data-source-1"
    assert captured["include_notion"] is True
    assert captured["include_qbit"] is True


def test_status_source_flags_set_include_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MC_NOTION_TOKEN", raising=False)
    monkeypatch.setattr(cli, "_qbit_client", lambda: pytest.fail("qbit client requested"))
    captured = _patch_status_api(monkeypatch)

    assert main(["status", "--source", "notion", "--runtime-root", str(tmp_path)]) == 1
    capsys.readouterr()
    assert captured["include_notion"] is True
    assert captured["include_qbit"] is False

    monkeypatch.setattr(cli, "_qbit_client", lambda: object())

    assert main(["status", "--source", "qbittorrent", "--runtime-root", str(tmp_path)]) == 0
    capsys.readouterr()
    assert captured["include_notion"] is False
    assert captured["include_qbit"] is True


def test_status_exits_zero_with_mismatches(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    monkeypatch.setattr(cli, "_qbit_client", lambda: object())
    _patch_status_api(monkeypatch, mismatches=("episode mismatch",))

    assert main(["status", "--runtime-root", str(tmp_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["mismatches"] == ["episode mismatch"]
    assert payload["errors"] == []


def test_status_source_env_falls_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    monkeypatch.setattr(cli, "_qbit_client", lambda: object())
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(tmp_path))
    captured = _patch_status_api(monkeypatch)

    assert main(["status", "--stage", "organize"]) == 0
    capsys.readouterr()

    assert captured["runtime_root"] == tmp_path
    assert captured["stage"] == "organize"


def test_status_partial_error_keeps_report(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MC_NOTION_TOKEN", raising=False)
    monkeypatch.setattr(cli, "_qbit_client", lambda: object())
    _patch_status_api(monkeypatch, mismatches=("mismatch",))

    assert main(["status"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["mismatches"] == ["mismatch"]
    assert "MC_NOTION_TOKEN" in payload["errors"][0]


def test_status_report_errors_exit_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    monkeypatch.setattr(cli, "_qbit_client", lambda: object())
    _patch_status_api(monkeypatch, mismatches=("mismatch",), errors=("notion query failed",))

    assert main(["status", "--runtime-root", str(tmp_path)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["mismatches"] == ["mismatch"]
    assert payload["errors"] == ["notion query failed"]


def test_status_requires_job_source(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MC_RUNTIME_ROOT", raising=False)
    monkeypatch.setattr(cli, "_qbit_client", lambda: pytest.fail("qbit client requested"))
    captured = _patch_status_api(monkeypatch)

    assert main(["status", "--source", "job"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert "job" in payload["errors"][0]
    assert "MC_RUNTIME_ROOT" in payload["errors"][0]
    assert payload["jobs"] == []
    assert captured["job_path"] is None
    assert captured["runtime_root"] is None


def test_status_requires_notion_data_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.delenv("MC_NOTION_DATA_SOURCE_ID", raising=False)
    captured = _patch_status_api(monkeypatch)

    assert main(["status", "--source", "notion", "--runtime-root", str(tmp_path)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert "MC_NOTION_DATA_SOURCE_ID" in payload["errors"][0]
    assert payload["jobs"] == []
    assert captured["notion_client"] is None
    assert captured.get("data_source_id") is None


def test_status_job_source_skips_clients(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MC_QBIT_URL", raising=False)
    monkeypatch.delenv("MC_NOTION_TOKEN", raising=False)
    monkeypatch.setattr(cli, "_qbit_client", lambda: pytest.fail("qbit client requested"))
    captured = _patch_status_api(monkeypatch)

    assert main(["status", "--source", "job", "--runtime-root", str(tmp_path)]) == 0
    capsys.readouterr()

    assert captured["notion_client"] is None
    assert captured["qbit_client"] is None


class FakeNotionClient:
    def __init__(self, *pages: dict[str, Any]) -> None:
        self.pages = list(pages) or [{"results": [], "has_more": False, "next_cursor": None}]
        self.calls: list[dict[str, Any]] = []

    def query_data_source(
        self,
        data_source_id: str,
        *,
        filter_value: dict[str, Any] | None = None,
        sorts: list[dict[str, str]] | None = None,
        start_cursor: str | None = None,
        page_size: int = 100,
        property_names: list[str] | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "data_source_id": data_source_id,
                "filter_value": filter_value,
                "sorts": sorts,
                "start_cursor": start_cursor,
                "page_size": page_size,
                "property_names": property_names,
            }
        )
        return self.pages[min(len(self.calls), len(self.pages)) - 1]


def test_notion_list_filters_and_rows(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    fake = FakeNotionClient({"results": [{"id": "page-1"}], "has_more": False})
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)
    _patch_status_api(monkeypatch)

    assert (
        main(["notion", "list", "--status", "Done", "--destination", "電影", "--limit", "5"]) == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["rows"] == [{"page_id": "page-1"}]
    call = fake.calls[0]
    assert call["data_source_id"] == "data-source-1"
    assert call["page_size"] == 5
    assert call["filter_value"] == {
        "and": [
            {"property": "狀態", "select": {"equals": "Done"}},
            {"property": "Destination", "select": {"equals": "電影"}},
        ]
    }


def test_notion_list_destination_accepts_free_text(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    fake = FakeNotionClient()
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)

    assert main(["notion", "list", "--destination", "自訂選項"]) == 0
    capsys.readouterr()
    assert fake.calls[0]["filter_value"] == {
        "property": "Destination",
        "select": {"equals": "自訂選項"},
    }


def test_notion_list_without_filters(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    fake = FakeNotionClient()
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)
    _patch_status_api(monkeypatch)

    assert main(["notion", "list"]) == 0
    assert json.loads(capsys.readouterr().out)["rows"] == []
    assert fake.calls[0]["filter_value"] is None


def test_notion_list_paginates(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    fake = FakeNotionClient(
        {
            "results": [{"id": "page-1"}, {"id": "page-2"}],
            "has_more": True,
            "next_cursor": "cursor-2",
        },
        {
            "results": [{"id": "page-3"}, {"id": "page-4"}],
            "has_more": False,
            "next_cursor": None,
        },
    )
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)
    _patch_status_api(monkeypatch)

    assert main(["notion", "list", "--limit", "3"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert [row["page_id"] for row in payload["rows"]] == ["page-1", "page-2", "page-3"]
    assert [call["start_cursor"] for call in fake.calls] == [None, "cursor-2"]
    assert [call["page_size"] for call in fake.calls] == [3, 1]
    assert payload["limited"] is True


def test_notion_list_default_fetches_all_pages(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    fake = FakeNotionClient(
        {
            "results": [{"id": "page-1"}, {"id": "page-2"}],
            "has_more": True,
            "next_cursor": "cursor-2",
        },
        {
            "results": [{"id": "page-3"}],
            "has_more": False,
            "next_cursor": None,
        },
    )
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)
    _patch_status_api(monkeypatch)

    assert main(["notion", "list"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert [row["page_id"] for row in payload["rows"]] == ["page-1", "page-2", "page-3"]
    assert payload["limited"] is False
    assert [call["page_size"] for call in fake.calls] == [100, 100]


def test_notion_list_limited_when_limit_stops_pagination(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    fake = FakeNotionClient(
        {
            "results": [{"id": "page-1"}, {"id": "page-2"}],
            "has_more": True,
            "next_cursor": "cursor-2",
        }
    )
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)
    _patch_status_api(monkeypatch)

    assert main(["notion", "list", "--limit", "2"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert [row["page_id"] for row in payload["rows"]] == ["page-1", "page-2"]
    assert payload["limited"] is True
    assert len(fake.calls) == 1


def test_notion_list_not_limited_when_source_exhausted(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    fake = FakeNotionClient({"results": [{"id": "page-1"}], "has_more": False})
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)
    _patch_status_api(monkeypatch)

    assert main(["notion", "list", "--limit", "5"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert len(payload["rows"]) == 1
    assert payload["limited"] is False


def test_notion_list_invalid_limit(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")

    with pytest.raises(SystemExit) as exc_info:
        main(["notion", "list", "--limit", "0"])

    assert exc_info.value.code == 2
    assert "--limit" in capsys.readouterr().err


def test_notion_list_requires_token(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MC_NOTION_TOKEN", raising=False)

    assert main(["notion", "list"]) == 1
    assert "MC_NOTION_TOKEN" in json.loads(capsys.readouterr().out)["errors"][0]


def test_notion_list_missing_data_source_never_emits_token(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "secret-token")
    monkeypatch.delenv("MC_NOTION_DATA_SOURCE_ID", raising=False)

    assert main(["notion", "list"]) == 1

    out = capsys.readouterr().out
    assert "MC_NOTION_DATA_SOURCE_ID" in json.loads(out)["errors"][0]
    assert "secret-token" not in out


_SYNC_ENV = {
    "MC_NOTION_TOKEN": "token",
    "MC_NOTION_DATA_SOURCE_ID": "data-source-1",
    "MC_QBIT_URL": "http://localhost:8080",
}


def _set_sync_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in _SYNC_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("MC_RUNTIME_ROOT", raising=False)


def _patch_sync_api(
    monkeypatch: pytest.MonkeyPatch,
    *,
    report_errors: tuple[str, ...] = (),
    sync_errors: tuple[str, ...] = (),
    planned: tuple[dict[str, Any], ...] = (),
) -> dict[str, Any]:
    captured: dict[str, Any] = {}
    mismatch = {"kind": "notion_complete_job_not_done"}

    class FakeReport:
        def __init__(self) -> None:
            self.errors = list(report_errors)

        def to_dict(self) -> dict[str, Any]:
            return {
                "notion_rows": [],
                "torrents": [],
                "jobs": [],
                "mismatches": [mismatch],
                "warnings": [],
                "errors": list(self.errors),
            }

    class FakeSyncReport:
        def __init__(self, dry_run: bool) -> None:
            self.dry_run = dry_run
            self.errors = list(sync_errors)

        def to_dict(self) -> dict[str, Any]:
            return {
                "checked": [],
                "planned": list(planned),
                "applied": [] if self.dry_run else list(planned),
                "skipped": [],
                "mismatches": [mismatch],
                "errors": list(self.errors),
            }

    def collect_status(**kwargs: Any) -> FakeReport:
        captured["collect"] = kwargs
        captured["report"] = FakeReport()
        return captured["report"]

    def sync_status(
        report: object, notion_client: object, *, dry_run: bool = False
    ) -> FakeSyncReport:
        captured["sync"] = {"report": report, "notion_client": notion_client, "dry_run": dry_run}
        return FakeSyncReport(dry_run)

    monkeypatch.setattr(cli, "collect_status", collect_status)
    monkeypatch.setattr(cli, "sync_status", sync_status)
    return captured


def test_task_sync_dry_run_shows_planned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_sync_env(monkeypatch)
    planned = ({"job_id": "c1", "from": "Downloading", "to": "Downloaded"},)
    captured = _patch_sync_api(monkeypatch, planned=planned)

    assert main(["task", "sync", "--runtime-root", str(tmp_path), "--dry-run"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["planned"] == list(planned)
    assert payload["applied"] == []
    assert payload["mismatches"] == [{"kind": "notion_complete_job_not_done"}]
    assert captured["sync"]["dry_run"] is True
    assert captured["sync"]["report"] is captured["report"]
    assert captured["collect"]["runtime_root"] == tmp_path
    assert captured["collect"]["job_path"] is None
    assert captured["collect"]["data_source_id"] == "data-source-1"


def test_task_sync_apply_writes_without_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_sync_env(monkeypatch)
    planned = ({"job_id": "c1", "from": "Downloading", "to": "Downloaded"},)
    captured = _patch_sync_api(monkeypatch, planned=planned)
    job = tmp_path / "job.json"

    assert main(["task", "sync", "--job", str(job)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["applied"] == list(planned)
    assert captured["sync"]["dry_run"] is False
    assert captured["collect"]["job_path"] == job


def test_task_sync_requires_env(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in _SYNC_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli, "collect_status", lambda **_: pytest.fail("collect requested"))
    monkeypatch.setattr(cli, "sync_status", lambda *_, **__: pytest.fail("sync requested"))

    assert main(["task", "sync", "--runtime-root", str(tmp_path)]) == 1

    errors = json.loads(capsys.readouterr().out)["errors"]
    for name in _SYNC_ENV:
        assert any(name in error for error in errors)
    assert not any("MC_QBIT_API_KEY" in error for error in errors)


def test_task_sync_works_with_cookie_auth_and_no_api_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_sync_env(monkeypatch)
    monkeypatch.setenv("MC_QBIT_USER", "admin")
    monkeypatch.setenv("MC_QBIT_PASSWORD", "s3cret")
    captured = _patch_sync_api(monkeypatch)

    assert main(["task", "sync", "--runtime-root", str(tmp_path), "--dry-run"]) == 0
    capsys.readouterr()

    qbit_config = captured["collect"]["qbit_client"].config
    assert qbit_config.app_auth == "cookie"
    assert qbit_config.api_key is None


def test_task_sync_requires_job_source(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_sync_env(monkeypatch)
    monkeypatch.setattr(cli, "collect_status", lambda **_: pytest.fail("collect requested"))
    monkeypatch.setattr(cli, "sync_status", lambda *_, **__: pytest.fail("sync requested"))

    assert main(["task", "sync"]) == 1

    errors = json.loads(capsys.readouterr().out)["errors"]
    assert "MC_RUNTIME_ROOT" in errors[0]


def test_task_sync_partial_report_errors_exit_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_sync_env(monkeypatch)
    captured = _patch_sync_api(monkeypatch, report_errors=("notion query failed",))

    assert main(["task", "sync", "--runtime-root", str(tmp_path)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == ["notion query failed"]
    assert payload["mismatches"] == [{"kind": "notion_complete_job_not_done"}]
    assert "sync" not in captured


def test_task_sync_sync_errors_exit_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_sync_env(monkeypatch)
    _patch_sync_api(monkeypatch, sync_errors=("Notion update failed for page p1",))

    assert main(["task", "sync", "--runtime-root", str(tmp_path)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == ["Notion update failed for page p1"]
    assert payload["planned"] == []


@pytest.mark.parametrize(
    "flat",
    [
        ["qbit-list"],
        ["qbit-export", "abc", "out.torrent"],
        ["stage", "--source", "a", "--staging", "b"],
        ["organize", "s", "o", "--mapping", "m"],
        ["organize-movie", "s", "l", "--folder-name", "F"],
        ["subtitles", "s", "c", "--mapping", "m"],
        ["nfo", "r", "--mapping", "m"],
        ["verify", "l", "--mapping", "m"],
        ["verify-movie", "l", "--folder-name", "F"],
        ["promote", "--candidate", "c", "--destination", "d"],
        ["replace", "--candidate", "c", "--target", "t", "--scope", "series"],
    ],
)
def test_flat_aliases_are_gone(flat: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(flat)

    assert exc_info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["task", "stage", "--source", "a", "--staging-root", "s", "--job", "c"],
        ["task", "stage", "--source-path", "a", "--staging", "s", "--job", "c"],
        [
            "task",
            "bind",
            "--notion-page",
            "p",
            "--qbit-hash",
            "h",
            "--media-root",
            "m",
            "--runtime-root",
            "c",
            "--staging-root",
            "s",
            "--library-root",
            "l",
        ],
        ["task", "deploy", "new", "--candidate", "c", "--destination-root", "d"],
        [
            "task",
            "deploy",
            "replace",
            "--candidate-root",
            "c",
            "--target",
            "t",
            "--scope",
            "series",
            "--job",
            "c",
        ],
        [
            "task",
            "organize",
            "series",
            "s",
            "o",
            "--mapping",
            "m",
            "--job",
            "c",
            "--transfer",
            "hardlink",
        ],
    ],
)
def test_removed_option_names_are_gone(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(argv)

    assert exc_info.value.code == 2
    capsys.readouterr()


def test_help_lists_canonical_commands(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0

    out = capsys.readouterr().out
    for name in ("status", "inventory", "qbittorrent", "notion", "task"):
        assert name in out


def test_task_help_lists_actions(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["task", "--help"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    for name in ("sync", "stage", "organize", "subtitles", "nfo", "verify", "deploy"):
        assert name in out


def test_qbittorrent_list_complete_filter(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeClient:
        def torrents(self, hashes: list[str] | None = None) -> list[TorrentStatus]:
            return [
                TorrentStatus(
                    hash="done",
                    name="Done",
                    state="uploading",
                    progress=1.0,
                    completion_on=1,
                    content_path="",
                    size=1,
                ),
                TorrentStatus(
                    hash="busy",
                    name="Busy",
                    state="downloading",
                    progress=0.5,
                    completion_on=0,
                    content_path="",
                    size=1,
                ),
            ]

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())

    assert main(["qbittorrent", "list", "--complete"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert [torrent["hash"] for torrent in payload["torrents"]] == ["done"]


def test_qbittorrent_export_canonical(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "release.torrent"

    class FakeClient:
        def export_torrent(self, torrent_hash: str, output: Path) -> None:
            output.write_bytes(f"torrent:{torrent_hash}".encode())

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())

    assert main(["qbittorrent", "export", "abc", str(destination)]) == 0

    assert destination.read_bytes() == b"torrent:abc"
    assert json.loads(capsys.readouterr().out)["hash"] == "abc"


def test_status_reads_real_runtime_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    job_dir = tmp_path / ".media-curator" / "jobs"
    job_dir.mkdir(parents=True)
    (job_dir / "job-1.json").write_text(
        json.dumps(
            {
                "job_id": "job-1",
                "stage": "organize",
                "runtime_root": str(tmp_path / "job"),
                "staging_root": str(tmp_path / "staging"),
                "library_root": str(tmp_path / "library"),
                "notion_page_id": "page-1",
                "qbit_hash": "abc123",
            }
        ),
        encoding="utf-8",
    )

    assert main(["status", "--source", "job", "--runtime-root", str(tmp_path)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert [item["job_id"] for item in payload["jobs"]] == ["job-1"]
    assert payload["errors"] == []


def test_stage_command_updates_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "download"
    source.mkdir()
    (source / "episode.mkv").write_bytes(b"video")
    staging = tmp_path / "staging"
    job = _job_file(tmp_path, staging_root=str(staging))

    assert (
        main(
            [
                "task",
                "stage",
                "--source-path",
                str(source),
                "--staging-root",
                str(staging),
                "--job",
                str(job),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert (staging / "episode.mkv").read_bytes() == b"video"
    assert (source / "episode.mkv").exists()

    state = json.loads(job.read_text(encoding="utf-8"))
    assert state["stage"] == "stage"
    assert state["source_path"] == str(source)


def test_stage_rejects_job_staging_mismatch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "download"
    source.mkdir()
    (source / "episode.mkv").write_bytes(b"video")
    job = _job_file(tmp_path)
    other_staging = tmp_path / "other-staging"

    assert (
        main(
            [
                "task",
                "stage",
                "--source-path",
                str(source),
                "--staging-root",
                str(other_staging),
                "--job",
                str(job),
            ]
        )
        == 1
    )

    assert "staging_root" in json.loads(capsys.readouterr().out)["errors"][0]
    assert not other_staging.exists()
    assert _job_stage(job) == "download"


def _mapping_file(tmp_path: Path) -> Path:
    mapping = tmp_path / "episode-map.json"
    mapping.write_text(
        json.dumps(
            {
                "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
                "episodes": [{"file": "Show - 01.mkv", "season": 1, "episode": 1, "title": "One"}],
            }
        ),
        encoding="utf-8",
    )
    return mapping


def _empty_organize_result(series_root: Path | None = None) -> MappedOrganizeResult:
    return MappedOrganizeResult(
        files_placed=[],
        subtitles=MappedSubtitleResult(placed=[], errors=[]),
        nfos=MappedNFOResult(created=[], updated=[], skipped=[], errors=[]),
        errors=[],
        series_root=series_root,
    )


def _patch_organize(monkeypatch: pytest.MonkeyPatch, result: Any) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    def fake(*_args: Any, **kwargs: Any) -> Any:
        captured.update(kwargs)
        return result

    monkeypatch.setattr(cli, "organize_mapped_series", fake)
    return captured


def test_organize_series_no_nfo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    captured = _patch_organize(monkeypatch, _empty_organize_result())
    mapping = _mapping_file(tmp_path)

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(mapping),
                "--no-nfo",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 0
    )

    assert captured["generate_nfo"] is False
    assert "place_subtitles" not in captured
    assert json.loads(capsys.readouterr().out)["errors"] == []


def test_organize_series_defaults_enable_nfo_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    captured = _patch_organize(monkeypatch, _empty_organize_result())
    mapping = _mapping_file(tmp_path)

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(mapping),
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 0
    )

    assert captured["generate_nfo"] is True
    assert "place_subtitles" not in captured
    capsys.readouterr()


def test_organize_series_rejects_no_subs_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--no-subs",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )

    assert exc_info.value.code == 2
    assert "--no-subs" in capsys.readouterr().err


def _movie_result(**kwargs: Any) -> MovieOrganizeResult:
    return MovieOrganizeResult(files_placed=[], extras=[], errors=[], **kwargs)


def test_organize_movie_omits_subtitle_placement(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _movie_result()
    captured: dict[str, Any] = {}

    def fake(*_args: Any, **kwargs: Any) -> MovieOrganizeResult:
        captured.update(kwargs)
        return result

    monkeypatch.setattr(cli, "organize_movie", fake)

    assert (
        main(
            [
                "task",
                "organize",
                "movie",
                "s",
                "l",
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 0
    )

    assert "place_subtitles" not in captured
    assert json.loads(capsys.readouterr().out)["errors"] == []


def test_organize_movie_rejects_no_subs_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(
            [
                "task",
                "organize",
                "movie",
                "s",
                "l",
                "--folder-name",
                "Movie (2026)",
                "--no-subs",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )

    assert exc_info.value.code == 2
    assert "--no-subs" in capsys.readouterr().err


def test_organize_movie_unpaired_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _movie_result(subtitles_unpaired=[tmp_path / "orphan.srt"])
    monkeypatch.setattr(cli, "organize_movie", lambda *_a, **_kw: result)

    assert (
        main(
            [
                "task",
                "organize",
                "movie",
                "s",
                "l",
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 1
    )

    payload = json.loads(capsys.readouterr().out)
    assert [Path(item).name for item in payload["subtitles"]["unpaired"]] == ["orphan.srt"]


def _patch_movie_subtitles(
    monkeypatch: pytest.MonkeyPatch, result: MappedSubtitleResult
) -> dict[str, Any]:
    captured: dict[str, Any] = {}

    def fake(staging: Path, library: Path, folder_name: str, **kwargs: Any) -> Any:
        captured.update(
            {"staging": staging, "library": library, "folder_name": folder_name, **kwargs}
        )
        return result

    monkeypatch.setattr(cli, "place_movie_subtitles", fake)
    return captured


def test_subtitles_movie_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "Movie.cht.srt"
    destination = tmp_path / "library" / "Movie (2026)" / "Movie.cht.srt"
    captured = _patch_movie_subtitles(
        monkeypatch, MappedSubtitleResult(placed=[(source, destination)], errors=[])
    )
    staging = tmp_path / "staging"
    library = tmp_path / "library"

    assert (
        main(
            [
                "task",
                "subtitles",
                "movie",
                str(staging),
                str(library),
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["placed"] == [{"source": str(source), "destination": str(destination)}]
    assert payload["skipped"] == []
    assert payload["unpaired"] == []
    assert payload["errors"] == []
    assert captured == {
        "staging": staging,
        "library": library,
        "folder_name": "Movie (2026)",
        "dry_run": False,
    }


def test_subtitles_movie_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    captured = _patch_movie_subtitles(
        monkeypatch, MappedSubtitleResult(placed=[], errors=[], skipped=[tmp_path / "a.srt"])
    )

    assert (
        main(
            [
                "task",
                "subtitles",
                "movie",
                "s",
                "l",
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(_job_file(tmp_path)),
                "--dry-run",
            ]
        )
        == 0
    )

    assert captured["dry_run"] is True
    assert [Path(item).name for item in json.loads(capsys.readouterr().out)["skipped"]] == ["a.srt"]


def test_subtitles_movie_unpaired_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_movie_subtitles(
        monkeypatch, MappedSubtitleResult(placed=[], errors=[], unpaired=[tmp_path / "o.srt"])
    )

    assert (
        main(
            [
                "task",
                "subtitles",
                "movie",
                "s",
                "l",
                "--folder-name",
                "F",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 1
    )

    assert [Path(item).name for item in json.loads(capsys.readouterr().out)["unpaired"]] == [
        "o.srt"
    ]


def test_subtitles_movie_errors_exit_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_movie_subtitles(
        monkeypatch, MappedSubtitleResult(placed=[], errors=["Subtitle destination conflict"])
    )

    assert (
        main(
            [
                "task",
                "subtitles",
                "movie",
                "s",
                "l",
                "--folder-name",
                "F",
                "--job",
                str(_job_file(tmp_path)),
            ]
        )
        == 1
    )

    assert json.loads(capsys.readouterr().out)["errors"] == ["Subtitle destination conflict"]


def test_subtitles_movie_requires_folder_name(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["task", "subtitles", "movie", "s", "l"])

    assert exc_info.value.code == 2
    assert "--folder-name" in capsys.readouterr().err


def _job_file(tmp_path: Path, stage: str = "download", **fields: Any) -> Path:
    path = tmp_path / "job.json"
    data: dict[str, Any] = {
        "job_id": "job-1",
        "stage": stage,
        "runtime_root": str(tmp_path / "job"),
        "staging_root": str(tmp_path / "staging"),
        "library_root": str(tmp_path / "library"),
        "notion_page_id": "page-1",
        "qbit_hash": "abc123",
    }
    data.update(fields)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _job_stage(path: Path) -> str:
    return json.loads(path.read_text(encoding="utf-8"))["stage"]


def _state(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _bind_argv(tmp_path: Path, *extra: str) -> list[str]:
    (tmp_path / "library").mkdir(parents=True, exist_ok=True)
    return [
        "task",
        "bind",
        "--notion-page",
        "page-1",
        "--qbit-hash",
        "abc123",
        "--runtime-root",
        str(tmp_path),
        "--staging-root",
        str(tmp_path / "staging"),
        "--library-root",
        str(tmp_path / "library"),
        *extra,
    ]


def test_bind_creates_default_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(_bind_argv(tmp_path)) == 0

    payload = json.loads(capsys.readouterr().out)
    path = Path(payload["job_path"])
    assert payload["job_id"] == "abc123"
    assert path == (tmp_path / ".media-curator" / "jobs" / "abc123.json")
    assert payload["dry_run"] is False
    assert payload["stage"] == "download"
    assert payload["notion_page_id"] == "page-1"
    assert payload["qbit_hash"] == "abc123"
    assert path.exists()


def test_bind_preserves_existing_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    job_path = _job_file(tmp_path, stage="verify")

    assert main(_bind_argv(tmp_path, "--job", str(job_path))) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["job_path"] == str(job_path)
    assert payload["job_id"] == "job-1"
    assert payload["stage"] == "verify"
    assert _job_stage(job_path) == "verify"


def test_bind_writes_optional_fields(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    job_path = tmp_path / "out" / "job.json"
    source = tmp_path / "downloads" / "Agent"
    source.mkdir(parents=True)

    assert (
        main(
            _bind_argv(
                tmp_path,
                "--job",
                str(job_path),
                "--qbit-name",
                "Release",
                "--source-path",
                str(source),
                "--tmdb-id",
                "123",
            )
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["qbit_name"] == "Release"
    assert payload["source_path"] == str(source)
    assert payload["tmdb_id"] == 123
    assert _job_stage(job_path) == "download"
    assert _state(job_path)["source_path"] == str(source)


def test_bind_dry_run_never_writes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    job_path = tmp_path / "out" / "job.json"

    assert main(_bind_argv(tmp_path, "--job", str(job_path), "--dry-run")) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["job_path"] == str(job_path)
    assert payload["stage"] == "download"
    assert not job_path.exists()


def test_bind_invalid_root_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    job_path = tmp_path / "job.json"
    argv = _bind_argv(tmp_path, "--job", str(job_path))
    argv[argv.index("--runtime-root") + 1] = ""

    assert main(argv) == 1

    assert "runtime_root must not be empty" in json.loads(capsys.readouterr().out)["errors"][0]
    assert not job_path.exists()


@pytest.mark.parametrize("flag", ["--runtime-root", "--library-root", "--source-path"])
def test_bind_rejects_equals_in_plain_paths(
    flag: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    job_path = tmp_path / "job.json"
    argv = _bind_argv(tmp_path, "--job", str(job_path))
    if flag not in argv:
        argv.extend([flag, ""])
    argv[argv.index(flag) + 1] = f"電影={tmp_path}"

    assert main(argv) == 1

    error = json.loads(capsys.readouterr().out)["errors"][0]
    assert "init uses Destination=path syntax" in error
    assert "plain paths" in error
    assert not job_path.exists()


def test_bind_requires_existing_library_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    job_path = tmp_path / "job.json"
    argv = _bind_argv(tmp_path, "--job", str(job_path))
    missing = tmp_path / "missing-library"
    argv[argv.index("--library-root") + 1] = str(missing)

    assert main(argv) == 1

    error = json.loads(capsys.readouterr().out)["errors"][0]
    assert "--library-root" in error
    assert str(missing) in error
    assert not job_path.exists()


def test_bind_requires_existing_source_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    job_path = tmp_path / "job.json"
    missing = tmp_path / "missing-source"
    argv = _bind_argv(tmp_path, "--job", str(job_path), "--source-path", str(missing))

    assert main(argv) == 1

    error = json.loads(capsys.readouterr().out)["errors"][0]
    assert "--source-path" in error
    assert str(missing) in error
    assert not job_path.exists()


def test_organize_series_advances_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    series_root = tmp_path / "library" / "Show (2026) [tmdbid-123]"
    _patch_organize(monkeypatch, _empty_organize_result(series_root))

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    assert json.loads(capsys.readouterr().out)["job"] == str(job_path)
    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["stage"] == "organize"
    assert state["media_type"] == "劇集"
    assert state["candidate_root"] == str(series_root)
    assert state["organize_output_root"] == str(Path("o").resolve())
    assert state["episode_map_path"] == str((tmp_path / "episode-map.json").resolve())
    assert state["verify_status"] is None


def test_organize_series_failure_keeps_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    failed = MappedOrganizeResult(
        files_placed=[],
        subtitles=MappedSubtitleResult(placed=[], errors=[]),
        nfos=MappedNFOResult(created=[], updated=[], skipped=[], errors=[]),
        errors=["boom"],
    )
    _patch_organize(monkeypatch, failed)

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    capsys.readouterr()
    assert _job_stage(job_path) == "download"


def test_organize_series_dry_run_keeps_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    _patch_organize(monkeypatch, _empty_organize_result())

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
                "--dry-run",
            ]
        )
        == 0
    )

    capsys.readouterr()
    assert _job_stage(job_path) == "download"


def test_organize_movie_advances_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    movie_root = tmp_path / "library" / "Movie (2026)"
    monkeypatch.setattr(
        cli, "organize_movie", lambda *_a, **_kw: _movie_result(movie_root=movie_root)
    )

    assert (
        main(
            [
                "task",
                "organize",
                "movie",
                "s",
                "l",
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    capsys.readouterr()
    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["stage"] == "organize"
    assert state["media_type"] == "電影"
    assert state["folder_name"] == "Movie (2026)"
    assert state["candidate_root"] == str(movie_root)
    assert state["verify_status"] is None


def test_organize_movie_unpaired_keeps_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    result = _movie_result(subtitles_unpaired=[tmp_path / "orphan.srt"])
    monkeypatch.setattr(cli, "organize_movie", lambda *_a, **_kw: result)

    assert (
        main(
            [
                "task",
                "organize",
                "movie",
                "s",
                "l",
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    capsys.readouterr()
    assert _job_stage(job_path) == "download"


def test_verify_series_advances_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="organize")
    monkeypatch.setattr(
        cli,
        "verify_mapped_library",
        lambda *_a, **_kw: VerificationResult(checked=[], errors=[]),
    )

    assert (
        main(
            [
                "task",
                "verify",
                "series",
                str(tmp_path),
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    capsys.readouterr()
    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["stage"] == "verify"
    assert state["verify_status"] == "passed"


def test_verify_series_failure_keeps_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="organize")
    monkeypatch.setattr(
        cli,
        "verify_mapped_library",
        lambda *_a, **_kw: VerificationResult(checked=[], errors=["missing"]),
    )

    assert (
        main(
            [
                "task",
                "verify",
                "series",
                str(tmp_path),
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    capsys.readouterr()
    assert _job_stage(job_path) == "organize"


def test_verify_movie_advances_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    movie = tmp_path / "Movie (2026)"
    movie.mkdir()
    (movie / "Movie.mkv").touch()
    job_path = _job_file(tmp_path, stage="organize")

    assert (
        main(
            [
                "task",
                "verify",
                "movie",
                str(tmp_path),
                "--folder-name",
                "Movie (2026)",
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    assert json.loads(capsys.readouterr().out)["job"] == str(job_path)
    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["stage"] == "verify"
    assert state["verify_status"] == "passed"


def test_verify_movie_failure_keeps_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    job_path = _job_file(tmp_path, stage="organize")

    assert (
        main(
            [
                "task",
                "verify",
                "movie",
                str(tmp_path),
                "--folder-name",
                "Absent (2026)",
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    capsys.readouterr()
    assert _job_stage(job_path) == "organize"


def test_deploy_new_advances_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    monkeypatch.setattr(
        cli,
        "promote_candidate",
        lambda *_a, **_kw: ReplaceResult(destination=tmp_path / "dest"),
    )

    assert (
        main(
            [
                "task",
                "deploy",
                "new",
                "--candidate-root",
                "c",
                "--destination-root",
                "d",
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    capsys.readouterr()
    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["stage"] == "done"
    assert state["destination_root"] == str(tmp_path / "dest")


def test_deploy_new_dry_run_keeps_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    monkeypatch.setattr(
        cli,
        "promote_candidate",
        lambda *_a, **_kw: ReplaceResult(destination=tmp_path / "dest"),
    )

    assert (
        main(
            [
                "task",
                "deploy",
                "new",
                "--candidate-root",
                "c",
                "--destination-root",
                "d",
                "--job",
                str(job_path),
                "--dry-run",
            ]
        )
        == 0
    )

    capsys.readouterr()
    assert _job_stage(job_path) == "verify"
    assert "destination_root" not in json.loads(job_path.read_text(encoding="utf-8"))


def test_deploy_requires_passed_verification(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="verify")
    monkeypatch.setattr(cli, "promote_candidate", lambda *_a, **_kw: pytest.fail("operation ran"))

    assert (
        main(
            [
                "task",
                "deploy",
                "new",
                "--candidate-root",
                "c",
                "--destination-root",
                "d",
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    assert "verify_status" in json.loads(capsys.readouterr().out)["errors"][0]
    assert _job_stage(job_path) == "verify"


def test_deploy_replace_advances_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    monkeypatch.setattr(
        cli,
        "replace_candidate",
        lambda *_a, **_kw: ReplaceResult(destination=tmp_path / "dest"),
    )

    assert (
        main(
            [
                "task",
                "deploy",
                "replace",
                "--candidate-root",
                "c",
                "--target-root",
                "t",
                "--scope",
                "series",
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    capsys.readouterr()
    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["stage"] == "done"
    assert state["target_root"] == "t"
    assert state["history"][-1]["task"] == "deploy_replace"


def test_deploy_replace_failure_keeps_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    monkeypatch.setattr(
        cli,
        "replace_candidate",
        lambda *_a, **_kw: ReplaceResult(destination=tmp_path / "dest", errors=["boom"]),
    )

    assert (
        main(
            [
                "task",
                "deploy",
                "replace",
                "--candidate-root",
                "c",
                "--target-root",
                "t",
                "--scope",
                "series",
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    capsys.readouterr()
    assert _job_stage(job_path) == "verify"


def _merge_tree(tmp_path: Path) -> tuple[Path, Path]:
    candidate = tmp_path / "candidate"
    target = tmp_path / "target"
    (candidate / "Season 01").mkdir(parents=True)
    (target / "Season 01").mkdir(parents=True)
    (candidate / "Season 01" / "Show - 02.mkv").write_text("episode two", encoding="utf-8")
    (target / "Season 01" / "Show - 01.mkv").write_text("episode one", encoding="utf-8")
    return candidate, target


def test_deploy_merge_advances_job_and_is_idempotent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate, target = _merge_tree(tmp_path)
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    argv = [
        "task",
        "deploy",
        "merge",
        "--candidate-root",
        str(candidate),
        "--target-root",
        str(target),
        "--season",
        "1",
        "--job",
        str(job_path),
    ]

    assert main(argv) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"] == {"move": 1, "skip_same_size": 0, "collision": 0}
    assert (target / "Season 01" / "Show - 02.mkv").is_file()
    state = _state(job_path)
    assert state["stage"] == "done"
    assert state["target_root"] == str(target)
    assert state["history"][-1]["task"] == "deploy_merge"

    assert main(argv) == 0

    rerun = json.loads(capsys.readouterr().out)
    assert rerun["counts"] == {"move": 0, "skip_same_size": 0, "collision": 0}
    assert _job_stage(job_path) == "done"
    history = _state(job_path)["history"]
    assert [entry["task"] for entry in history].count("deploy_merge") == 2


def test_deploy_merge_dry_run_shows_counts_and_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate, target = _merge_tree(tmp_path)
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")

    assert (
        main(
            [
                "task",
                "deploy",
                "merge",
                "--candidate-root",
                str(candidate),
                "--target-root",
                str(target),
                "--season",
                "1",
                "--job",
                str(job_path),
                "--dry-run",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["counts"] == {"move": 1, "skip_same_size": 0, "collision": 0}
    assert payload["collision_paths"] == []
    assert "no backup; nothing deleted or overwritten" in payload["notes"]
    assert (candidate / "Season 01" / "Show - 02.mkv").is_file()
    assert not (target / "Season 01" / "Show - 02.mkv").exists()
    assert _job_stage(job_path) == "verify"


def test_deploy_merge_requires_passed_verification(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate, target = _merge_tree(tmp_path)
    job_path = _job_file(tmp_path, stage="verify")

    assert (
        main(
            [
                "task",
                "deploy",
                "merge",
                "--candidate-root",
                str(candidate),
                "--target-root",
                str(target),
                "--season",
                "1",
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    assert "verify_status" in json.loads(capsys.readouterr().out)["errors"][0]
    assert (candidate / "Season 01" / "Show - 02.mkv").is_file()
    assert _job_stage(job_path) == "verify"


def test_missing_job_blocks_operation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "organize_mapped_series", lambda *_a, **_kw: pytest.fail("operation ran")
    )
    monkeypatch.setattr(cli, "promote_candidate", lambda *_a, **_kw: pytest.fail("operation ran"))

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(tmp_path / "absent.json"),
            ]
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)["errors"]

    assert (
        main(
            [
                "task",
                "deploy",
                "new",
                "--candidate-root",
                "c",
                "--destination-root",
                "d",
                "--job",
                str(tmp_path / "absent.json"),
            ]
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)["errors"]


def test_invalid_job_blocks_operation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = tmp_path / "job.json"
    job_path.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(
        cli, "verify_mapped_library", lambda *_a, **_kw: pytest.fail("operation ran")
    )

    assert (
        main(
            [
                "task",
                "verify",
                "series",
                str(tmp_path),
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    assert "Invalid job JSON" in json.loads(capsys.readouterr().out)["errors"][0]


def test_bind_conflicting_ids_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    job_path = _job_file(tmp_path)

    assert main(_bind_argv(tmp_path, "--job", str(job_path), "--qbit-hash", "other")) == 1

    assert "qbit_hash" in json.loads(capsys.readouterr().out)["errors"][0]
    assert _job_stage(job_path) == "download"


def test_done_job_not_regressed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="done", verify_status="passed")
    _patch_organize(monkeypatch, _empty_organize_result())
    monkeypatch.setattr(
        cli,
        "verify_mapped_library",
        lambda *_a, **_kw: VerificationResult(checked=[], errors=[]),
    )

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert _job_stage(job_path) == "done"

    assert (
        main(
            [
                "task",
                "verify",
                "series",
                str(tmp_path),
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 0
    )
    capsys.readouterr()
    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["stage"] == "done"
    assert state["verify_status"] == "passed"


def test_unknown_job_stage_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="bogus")
    _patch_organize(monkeypatch, _empty_organize_result())

    assert (
        main(
            [
                "task",
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(_mapping_file(tmp_path)),
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    assert "Unknown job stage" in json.loads(capsys.readouterr().out)["errors"][0]


class _RecordingNotion:
    """Notion client stub recording property writes."""

    def __init__(self) -> None:
        self.writes: list[tuple[str, dict[str, Any]]] = []

    def update_page_properties(self, page_id: str, properties: dict[str, Any]) -> dict[str, Any]:
        self.writes.append((page_id, properties))
        return {"id": page_id}


def test_notion_set_status_writes_only_status(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _RecordingNotion()
    monkeypatch.setattr(cli, "_notion_client", lambda: fake)

    assert main(["notion", "set-status", "page-1", "Verifying"]) == 0

    assert fake.writes == [("page-1", {"狀態": {"select": {"name": "Verifying"}}})]
    assert json.loads(capsys.readouterr().out)["status"] == "Verifying"


def test_notion_set_status_dry_run_performs_no_mutation(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "_notion_client", lambda: pytest.fail("client requested"))

    assert main(["notion", "set-status", "page-1", "Organizing", "--dry-run"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["planned"] == {"properties": {"狀態": {"select": {"name": "Organizing"}}}}


@pytest.mark.parametrize("status", ["Done", "Downloaded"])
def test_notion_set_status_rejects_other_values(
    status: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["notion", "set-status", "page-1", status])

    assert exc_info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_notion_help_lists_actions(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["notion", "--help"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    for name in ("list", "set-status", "row-create"):
        assert name in out
