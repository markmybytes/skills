"""Tests for the context init command and UTF-8/host-race hardening."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

import media_curator.cli as cli
import media_curator.config as config
import media_curator.init as init
import media_curator.job as job
from media_curator.cli import main


@pytest.fixture(autouse=True)
def _isolated_media_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in (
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
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        config, "config_path", lambda: tmp_path / "home" / "media-curator" / "config.json"
    )


def test_context_init_dry_run_prints_planned_content_without_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "CONTEXT.md"

    assert (
        main(
            [
                "context",
                "init",
                "--file",
                str(target),
                "--library-root",
                "電影=電影",
                "--library-root",
                "電影=電影4K",
                "--note",
                "NAS mount is Z:",
                "--dry-run",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["written"] is False
    content = payload["content"]
    assert "STATUS: template" not in content
    assert "library_root/電影: 電影, 電影4K" in content
    assert "share_root" not in content
    assert "qbit_download_root" not in content
    assert f"verified:          {datetime.now().date().isoformat()}" in content
    assert "NAS mount is Z:" in content
    assert payload["planned"]["content"] == content
    assert not target.exists()


def test_context_init_fills_missing_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "meta" / "CONTEXT.md"

    assert (
        main(
            [
                "context",
                "init",
                "--file",
                str(target),
                "--library-root",
                "劇集=Anime",
                "--note",
                "line one",
                "--note",
                "line two",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["written"] is True
    text = target.read_text(encoding="utf-8")
    assert "STATUS: template" not in text
    assert "library_root/劇集: Anime" in text
    today = datetime.now().date().isoformat()
    assert f"verified:          {today}" in text
    note_lines = [line for line in text.splitlines() if "line one" in line or "line two" in line]
    assert len(note_lines) == 2
    assert all(today in line for line in note_lines)


def test_context_init_fills_packaged_template_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "CONTEXT.md"
    target.write_text(init._CONTEXT_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")

    assert main(["context", "init", "--file", str(target), "--library-root", "電影=Movies"]) == 0
    capsys.readouterr()
    text = target.read_text(encoding="utf-8")
    assert "STATUS: template" not in text
    assert "library_root/電影: Movies" in text
    assert "qbit_download_root" not in text


def test_context_init_refuses_filled_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "CONTEXT.md"
    original = "# filled\n\n## Environment\nlibrary_root/電影: Movies\n"
    target.write_text(original, encoding="utf-8")

    assert main(["context", "init", "--file", str(target)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"]
    error = payload["errors"][0]
    assert "CONTEXT.md is filled" in error
    assert "append via dated entries instead" in error
    assert "never overwrite" in error
    assert target.read_text(encoding="utf-8") == original


def test_context_init_note_appends_to_filled_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "CONTEXT.md"
    original = (
        "# context\n\n## Environment\n\n```\nlibrary_root/電影: Movies\n```\n\n"
        "## Open\n\n- old note\n"
    )
    target.write_text(original, encoding="utf-8")

    assert main(["context", "init", "--file", str(target), "--note", "new fact"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["written"] is True
    today = datetime.now().date().isoformat()
    text = target.read_text(encoding="utf-8")
    assert f"- {today}: new fact" in text
    assert "library_root/電影: Movies" in text
    assert "- old note" in text
    assert text.index("- old note") < text.index("new fact")


def test_context_set_rewrites_one_line_and_appends_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "CONTEXT.md"
    original = (
        "# context\n\n## Environment\n\n```\n"
        "library_root/電影: Movies\n"
        "verified:          2026-12-01\n"
        "```\n\n## Open\n\n- old note\n"
    )
    target.write_text(original, encoding="utf-8")

    assert main(["context", "set", "library_root/電影", "Films", "--file", str(target)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["key"] == "library_root/電影"
    assert payload["old"] == "Movies"
    assert payload["new"] == "Films"
    text = target.read_text(encoding="utf-8")
    assert "library_root/電影: Films\n" in text
    assert "library_root/電影: Movies\n" not in text
    assert "verified:          2026-12-01" in text
    assert "- old note" in text
    today = datetime.now().date().isoformat()
    assert f"- {today}: context set library_root/電影: Movies -> Films" in text


def test_context_set_refuses_unknown_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "CONTEXT.md"
    original = "# context\n\n## Environment\n\n```\nlibrary_root/電影: Movies\n```\n"
    target.write_text(original, encoding="utf-8")

    assert main(["context", "set", "library_root/Unknown", "X", "--file", str(target)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert any("Unknown Environment key" in error for error in payload["errors"])
    assert target.read_text(encoding="utf-8") == original


def test_context_set_dry_run_prints_plan_without_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "CONTEXT.md"
    original = "# context\n\n## Environment\n\n```\njellyfin_libs: /old\n```\n"
    target.write_text(original, encoding="utf-8")

    assert (
        main(
            [
                "context",
                "set",
                "jellyfin_libs",
                "/new",
                "--file",
                str(target),
                "--dry-run",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["written"] is False
    assert payload["planned"]["line"] == "jellyfin_libs: /new"
    assert target.read_text(encoding="utf-8") == original


def test_context_set_uses_config_runtime_root_when_file_omitted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "media"
    meta = root / ".media-curator"
    meta.mkdir(parents=True)
    target = meta / "CONTEXT.md"
    target.write_text(
        "# context\n\n## Environment\n\n```\nqbit_download_root: Downloads\n```\n",
        encoding="utf-8",
    )
    config_file = tmp_path / "home" / "media-curator" / "config.json"
    config_file.parent.mkdir(parents=True)
    config_file.write_text(json.dumps({"runtime_root": str(root)}), encoding="utf-8")

    assert main(["context", "set", "qbit_download_root", "NewDownloads"]) == 0

    assert "qbit_download_root: NewDownloads" in target.read_text(encoding="utf-8")


def test_force_utf8_stdio_reconfigures_both_streams() -> None:
    calls: list[tuple[str, str]] = []

    class FakeStream:
        def __init__(self, name: str) -> None:
            self.name = name

        def reconfigure(self, *, encoding: str) -> None:
            calls.append((self.name, encoding))

    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(cli.sys, "stdout", FakeStream("out"))
        monkeypatch.setattr(cli.sys, "stderr", FakeStream("err"))
        cli._force_utf8_stdio()
    finally:
        monkeypatch.undo()

    assert calls == [("out", "utf-8"), ("err", "utf-8")]


def _write_job(path: Path, **fields: Any) -> Path:
    data: dict[str, Any] = {
        "job_id": "job-1",
        "stage": "download",
        "runtime_root": str(path.parent / "root"),
        "staging_root": str(path.parent / "staging"),
        "library_root": str(path.parent / "library"),
        "notion_page_id": "page-1",
        "qbit_hash": "abc123",
    }
    data.update(fields)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_stage_command_rejects_recent_other_host_mutation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
    monkeypatch.setattr(job, "_now", lambda: now)
    monkeypatch.setattr(job, "_hostname", lambda: "host-b")
    source = tmp_path / "download"
    source.mkdir()
    (source / "episode.mkv").write_bytes(b"video")
    staging = tmp_path / "staging"
    job_path = _write_job(
        tmp_path / "job.json",
        staging_root=str(staging),
        last_host="host-a",
        last_op_ts=(now - timedelta(minutes=5)).isoformat(),
    )
    before = job_path.read_text(encoding="utf-8")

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
                str(job_path),
            ]
        )
        == 1
    )

    payload = json.loads(capsys.readouterr().out)
    error = payload["errors"][0]
    assert "host-a" in error
    assert "host-b" in error
    assert (now - timedelta(minutes=5)).isoformat() in error
    assert job_path.read_text(encoding="utf-8") == before


def test_stage_command_proceeds_after_stale_other_host_and_stamps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
    monkeypatch.setattr(job, "_now", lambda: now)
    monkeypatch.setattr(job, "_hostname", lambda: "host-b")
    source = tmp_path / "download"
    source.mkdir()
    (source / "episode.mkv").write_bytes(b"video")
    staging = tmp_path / "staging"
    job_path = _write_job(
        tmp_path / "job.json",
        staging_root=str(staging),
        last_host="host-a",
        last_op_ts=(now - timedelta(minutes=31)).isoformat(),
    )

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
                str(job_path),
            ]
        )
        == 0
    )
    capsys.readouterr()

    state = json.loads(job_path.read_text(encoding="utf-8"))
    assert state["last_host"] == "host-b"
    assert state["last_op_ts"] == now.isoformat()


def test_bind_existing_job_rejects_recent_other_host(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
    monkeypatch.setattr(job, "_now", lambda: now)
    monkeypatch.setattr(job, "_hostname", lambda: "host-b")
    library = tmp_path / "library"
    library.mkdir()
    job_path = _write_job(
        tmp_path / "job.json",
        last_host="host-a",
        last_op_ts=(now - timedelta(minutes=2)).isoformat(),
    )
    before = job_path.read_text(encoding="utf-8")

    assert (
        main(
            [
                "task",
                "bind",
                "--notion-page",
                "page-1",
                "--qbit-hash",
                "abc123",
                "--runtime-root",
                str(tmp_path),
                "--library-root",
                str(library),
                "--job",
                str(job_path),
            ]
        )
        == 1
    )

    payload = json.loads(capsys.readouterr().out)
    assert "host-a" in payload["errors"][0]
    assert "host-b" in payload["errors"][0]
    assert job_path.read_text(encoding="utf-8") == before


def test_task_sync_rejects_recent_other_host_mutation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
    monkeypatch.setattr(job, "_now", lambda: now)
    monkeypatch.setattr(job, "_hostname", lambda: "host-b")
    for name, value in (
        ("MC_NOTION_TOKEN", "token"),
        ("MC_NOTION_DATA_SOURCE_ID", "source-1"),
        ("MC_QBIT_URL", "http://localhost:8080"),
    ):
        monkeypatch.setenv(name, value)
    root = tmp_path / "root"
    job_path = _write_job(
        root / ".media-curator" / "jobs" / "job-1.json",
        last_host="host-a",
        last_op_ts=(now - timedelta(minutes=3)).isoformat(),
    )
    monkeypatch.setattr(cli, "collect_status", lambda **_kw: pytest.fail("collect requested"))

    assert main(["task", "sync", "--runtime-root", str(root), "--dry-run"]) == 1

    error = json.loads(capsys.readouterr().out)["errors"][0]
    assert "host-a" in error
    assert "host-b" in error
    assert (now - timedelta(minutes=3)).isoformat() in error
    assert job_path.exists()
