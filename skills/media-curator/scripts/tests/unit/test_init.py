"""Tests for the ``init`` setup command and ``run_init``."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

import media_curator.cli as cli
import media_curator.init as init
import media_curator.init as init_mod
from media_curator.cli import main
from media_curator.init import _CONTEXT_TEMPLATE as _context_template
from media_curator.init import run_init
from media_curator.services.notion import NotionError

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
    "MC_JOB_ROOT",
)

_SYNC_ENV = {
    "MC_NOTION_TOKEN": "token",
    "MC_NOTION_DATA_SOURCE_ID": "data-source-1",
    "MC_QBIT_URL": "http://localhost:8080",
}


@pytest.fixture(autouse=True)
def _isolated_media_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disable dotenv loading so tests never read the developer's real .env."""
    for name in _MC_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli, "_dotenv_paths", lambda: [])


def _set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in _SYNC_ENV.items():
        monkeypatch.setenv(name, value)


def _job_root(tmp_path: Path) -> Path:
    root = tmp_path / "media"
    root.mkdir()
    return root


def _checks(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {check["name"]: check for check in payload["checks"]}


class FakeNotion:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def query_data_source(
        self,
        data_source_id: str,
        *,
        page_size: int = 100,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if self.error is not None:
            raise self.error
        self.calls.append({"data_source_id": data_source_id, "page_size": page_size, **kwargs})
        return {"results": [], "has_more": False, "next_cursor": None}


class FakeQBit:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def torrents(self) -> list[Any]:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return []


def test_missing_job_root_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    missing = tmp_path / "absent"

    assert main(["init", "--job-root", str(missing)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"]
    assert "job_root" in payload["errors"][0]
    assert str(missing) in payload["errors"][0]
    assert _checks(payload)["job_root"]["ok"] is False


def test_init_creates_dirs_idempotently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _job_root(tmp_path)

    assert main(["init", "--job-root", str(root)]) == 0
    first = json.loads(capsys.readouterr().out)
    checks = _checks(first)
    assert checks["jobs_dir"]["ok"] is True
    assert checks["jobs_dir"]["detail"].startswith("created")
    assert checks["staging_dir"]["detail"].startswith("created")
    assert (root / ".media-curator" / "jobs").is_dir()
    assert (root / ".media-curator" / "staging").is_dir()
    assert first["errors"] == []

    assert main(["init", "--job-root", str(root)]) == 0
    second = json.loads(capsys.readouterr().out)
    checks = _checks(second)
    assert checks["jobs_dir"]["detail"].startswith("already present")
    assert checks["staging_dir"]["detail"].startswith("already present")


def test_context_file_created_from_template_and_left_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _job_root(tmp_path)
    target = root / ".media-curator" / "CONTEXT.md"

    assert main(["init", "--job-root", str(root)]) == 0
    first = json.loads(capsys.readouterr().out)
    assert _checks(first)["context_file"]["detail"].startswith("created")
    assert target.is_file()
    template = _context_template.read_text(encoding="utf-8")
    assert target.read_text(encoding="utf-8") == template
    assert "## Environment" in template

    target.write_text("user-written entry\n", encoding="utf-8")
    assert main(["init", "--job-root", str(root)]) == 0
    second = json.loads(capsys.readouterr().out)
    assert _checks(second)["context_file"]["detail"].startswith("already present")
    assert target.read_text(encoding="utf-8") == "user-written entry\n"


def test_layout_reports_resolved_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _job_root(tmp_path)
    movies = tmp_path / "movies"
    movies.mkdir()

    assert (
        main(
            [
                "init",
                "--job-root",
                str(root),
                "--library-root",
                f"電影={movies}",
            ]
        )
        == 0
    )

    layout = json.loads(capsys.readouterr().out)["layout"]
    assert Path(layout["job_files"]) == (root / ".media-curator" / "jobs").resolve()
    assert layout["staging_pattern"] == (
        (root / ".media-curator" / "staging").resolve().as_posix() + "/<job_id>/"
    )
    assert layout["library_roots"] == {"電影": str(movies.resolve())}


def test_missing_library_root_reports_key_and_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _job_root(tmp_path)
    missing = tmp_path / "missing-library"

    assert (
        main(
            [
                "init",
                "--job-root",
                str(root),
                "--library-root",
                f"劇集={missing}",
            ]
        )
        == 1
    )

    payload = json.loads(capsys.readouterr().out)
    assert any("劇集" in error and str(missing) in error for error in payload["errors"])
    assert _checks(payload)["library_root:劇集"]["ok"] is False


def test_missing_env_lists_all_names(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _job_root(tmp_path)

    assert main(["init", "--job-root", str(root)]) == 1

    payload = json.loads(capsys.readouterr().out)
    for name in _SYNC_ENV:
        assert any(name in error for error in payload["errors"])
        assert _checks(payload)[f"env:{name}"]["ok"] is False


def test_live_ping_success_with_fakes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _job_root(tmp_path)
    notion = FakeNotion()
    qbit = FakeQBit()
    monkeypatch.setattr(cli, "_notion_client", lambda: notion)
    monkeypatch.setattr(cli, "_qbit_client", lambda: qbit)
    monkeypatch.setattr(init_mod, "probe_available", lambda: True)

    assert main(["init", "--job-root", str(root), "--live"]) == 0

    payload = json.loads(capsys.readouterr().out)
    checks = _checks(payload)
    assert payload["errors"] == []
    assert checks["notion_ping"]["ok"] is True
    assert checks["qbit_ping"]["ok"] is True
    assert checks["ffmpeg"]["ok"] is True
    assert notion.calls[0]["page_size"] == 1
    assert notion.calls[0]["data_source_id"] == "data-source-1"
    assert qbit.calls == 1


def test_live_ping_failure_reports_error_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _job_root(tmp_path)
    monkeypatch.setattr(
        cli, "_notion_client", lambda: FakeNotion(NotionError("notion unreachable"))
    )
    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeQBit(RuntimeError("qbit refused")))

    assert main(["init", "--job-root", str(root), "--live"]) == 1

    payload = json.loads(capsys.readouterr().out)
    errors = payload["errors"]
    assert any("notion unreachable" in error for error in errors)
    assert any("qbit refused" in error for error in errors)
    checks = _checks(payload)
    assert checks["notion_ping"]["ok"] is False
    assert checks["qbit_ping"]["ok"] is False


def test_live_with_missing_env_does_not_crash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _job_root(tmp_path)
    monkeypatch.setattr(cli, "_notion_client", lambda: pytest.fail("client requested"))
    monkeypatch.setattr(cli, "_qbit_client", lambda: pytest.fail("client requested"))

    assert main(["init", "--job-root", str(root), "--live"]) == 1

    payload = json.loads(capsys.readouterr().out)
    for name in _SYNC_ENV:
        assert any(name in error for error in payload["errors"])


def test_ffmpeg_absent_is_report_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _job_root(tmp_path)
    monkeypatch.setattr(init_mod, "probe_available", lambda: False)

    assert main(["init", "--job-root", str(root)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert _checks(payload)["ffmpeg"]["ok"] is False


def test_ffmpeg_check_can_be_skipped(tmp_path: Path) -> None:
    root = _job_root(tmp_path)

    report = run_init(root, {}, ffmpeg_check=False)

    assert "ffmpeg" not in {check["name"] for check in report.checks}


@pytest.mark.parametrize("value", ["電影", "電影=", "=/path", "=path", ""])
def test_malformed_library_root_is_usage_error(
    value: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["init", "--job-root", str(tmp_path), "--library-root", value])

    assert exc_info.value.code == 2
    assert "--library-root" in capsys.readouterr().err


def test_live_client_build_failure_reports_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Env present but invalid auth config surfaces the config error text."""
    _set_env(monkeypatch)
    monkeypatch.setenv("MC_QBIT_AUTH", "bearer")
    monkeypatch.setenv("MC_QBIT_PROXY_USER", "proxy")
    monkeypatch.setenv("MC_QBIT_PROXY_PASSWORD", "secret")
    root = _job_root(tmp_path)

    assert main(["init", "--job-root", str(root), "--live"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert any("qBittorrent client not built" in e for e in payload["errors"]), payload["errors"]


def test_env_location_home_seeds_and_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "appdata"
    monkeypatch.setattr(os, "environ", {**os.environ, "APPDATA": str(home)})
    monkeypatch.setattr(init, "home_env_path", lambda: home / "media-curator" / ".env")
    monkeypatch.chdir(tmp_path)
    _set_env(monkeypatch)
    root = _job_root(tmp_path)
    seeded = home / "media-curator" / ".env"

    assert main(["init", "--job-root", str(root), "--env-location", str(seeded)]) == 0

    assert seeded.is_file()
    assert "MC_NOTION_TOKEN=" in seeded.read_text(encoding="utf-8")
    payload = json.loads(capsys.readouterr().out)
    env_check = next(c for c in payload["checks"] if c["name"] == "env_file")
    assert env_check["ok"] and str(seeded) in env_check["detail"]


def test_env_location_job_root_seeds_under_share(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _set_env(monkeypatch)
    root = _job_root(tmp_path)

    seeded = root / ".media-curator" / ".env"

    assert main(["init", "--job-root", str(root), "--env-location", str(seeded)]) == 0
    assert seeded.is_file()
    payload = json.loads(capsys.readouterr().out)
    env_check = next(c for c in payload["checks"] if c["name"] == "env_file")
    assert env_check["ok"] and str(seeded) in env_check["detail"]


def test_env_existing_file_is_never_overwritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(init, "home_env_path", lambda: tmp_path / "home" / "media-curator" / ".env")
    (tmp_path / "home" / "media-curator").mkdir(parents=True)
    existing = tmp_path / "home" / "media-curator" / ".env"
    existing.write_text("MC_NOTION_TOKEN=keep\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _set_env(monkeypatch)
    root = _job_root(tmp_path)

    assert main(["init", "--job-root", str(root), "--env-location", str(existing)]) == 0

    assert existing.read_text(encoding="utf-8") == "MC_NOTION_TOKEN=keep\n"
    assert not (root / ".media-curator" / ".env").exists()
    payload = json.loads(capsys.readouterr().out)
    env_check = next(c for c in payload["checks"] if c["name"] == "env_file")
    assert env_check["ok"] and str(existing) in env_check["detail"]


def test_env_missing_without_location_reports_choice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(init, "home_env_path", lambda: tmp_path / "nowhere" / ".env")
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.chdir(tmp_path)
    root = _job_root(tmp_path)

    assert main(["init", "--job-root", str(root)]) == 1

    payload = json.loads(capsys.readouterr().out)
    env_check = next(c for c in payload["checks"] if c["name"] == "env_file")
    assert not env_check["ok"]
    assert "--env-location" in env_check["detail"]
