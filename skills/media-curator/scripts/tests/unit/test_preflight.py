"""Tests for the read-only ``preflight`` command."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

import media_curator.init as init
from media_curator.cli import main


@pytest.fixture(autouse=True)
def _isolated_preflight_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MC_RUNTIME_ROOT", raising=False)
    monkeypatch.delenv("MC_ENV_FILE", raising=False)
    monkeypatch.delenv("MC_QBIT_URL", raising=False)
    monkeypatch.delenv("MC_QBIT_MOUNT", raising=False)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(init, "home_env_path", lambda: tmp_path / "home" / ".env")
    monkeypatch.setattr("media_curator.preflight.shutil.which", lambda _name: None)


def _run(capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    code = main(["preflight"])
    payload = json.loads(capsys.readouterr().out)
    return code, payload


def _tree(root: Path) -> dict[str, bytes | None]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


def test_no_runtime_root(capsys: pytest.CaptureFixture[str]) -> None:
    code, payload = _run(capsys)
    assert code == 1
    assert payload == {
        "state": "no_runtime_root",
        "runtime_root": None,
        "resolved_from": None,
        "context_file": None,
        "top_level_dirs": [],
        "message": (
            "MC_RUNTIME_ROOT is not set on this host. Ask the user: set up a new runtime "
            "data root, or use an existing one. Recommended default: place .media-curator/ "
            "under the library root (the media share root), e.g. "
            "<library root>/.media-curator/. Then ask for the share root path as this host "
            "mounts it. Then run: init --runtime-root <path>. Never guess the path. Never ask "
            "the user to write an env file by hand."
        ),
        "ffmpeg": False,
        "ffmpeg_detail": "missing: ffprobe, ffmpeg",
        "qbit_env": False,
        "qbit_env_source": None,
        "qbit_mount": False,
        "qbit_mount_source": None,
        "share_env": False,
        "errors": [],
    }


def test_real_env_wins(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "real"
    root.mkdir()
    (tmp_path / "cwd" / ".env").write_text(
        f"MC_RUNTIME_ROOT={tmp_path / 'cwd'}\n", encoding="utf-8"
    )
    home = tmp_path / "home" / ".env"
    home.parent.mkdir()
    home.write_text(f"MC_RUNTIME_ROOT={tmp_path / 'home'}\n", encoding="utf-8")
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    _, payload = _run(capsys)
    assert payload["resolved_from"] == "real_env"
    assert payload["runtime_root"] == str(root)


def test_mc_env_file_resolves(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "explicit"
    root.mkdir()
    explicit = tmp_path / "explicit.env"
    explicit.write_text(f"MC_RUNTIME_ROOT={root}\n", encoding="utf-8")
    (tmp_path / "cwd" / ".env").write_text(
        f"MC_RUNTIME_ROOT={tmp_path / 'cwd'}\n", encoding="utf-8"
    )
    home = tmp_path / "home" / ".env"
    home.parent.mkdir()
    home.write_text(f"MC_RUNTIME_ROOT={tmp_path / 'home'}\n", encoding="utf-8")
    monkeypatch.setenv("MC_ENV_FILE", str(explicit))
    _, payload = _run(capsys)
    assert payload["resolved_from"] == "MC_ENV_FILE"
    assert payload["runtime_root"] == str(root)


def test_cwd_env_resolves_when_explicit_file_has_no_runtime_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "cwd_root"
    root.mkdir()
    explicit = tmp_path / "explicit.env"
    explicit.write_text("MC_QBIT_URL=http://localhost:8080\n", encoding="utf-8")
    (tmp_path / "cwd" / ".env").write_text(f"MC_RUNTIME_ROOT={root}\n", encoding="utf-8")
    home = tmp_path / "home" / ".env"
    home.parent.mkdir()
    home.write_text(f"MC_RUNTIME_ROOT={tmp_path / 'home'}\n", encoding="utf-8")
    monkeypatch.setenv("MC_ENV_FILE", str(explicit))
    _, payload = _run(capsys)
    assert payload["resolved_from"] == "cwd_env"
    assert payload["runtime_root"] == str(root)
    assert "MC_RUNTIME_ROOT" not in os.environ


def test_home_file_resolves_when_earlier_value_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "home_root"
    root.mkdir()
    (tmp_path / "cwd" / ".env").write_text("MC_RUNTIME_ROOT=\n", encoding="utf-8")
    home = tmp_path / "home" / ".env"
    home.parent.mkdir()
    home.write_text(f"MC_RUNTIME_ROOT={root}\n", encoding="utf-8")
    _, payload = _run(capsys)
    assert payload["resolved_from"] == "home_file"
    assert payload["runtime_root"] == str(root)


def test_runtime_root_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "missing"
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(missing))
    code, payload = _run(capsys)
    assert code == 1
    assert payload == {
        "state": "runtime_root_missing",
        "runtime_root": str(missing),
        "resolved_from": "real_env",
        "context_file": None,
        "top_level_dirs": [],
        "message": (
            f"MC_RUNTIME_ROOT={missing} (from real_env) is not an existing directory on this "
            "host. Ask the user to confirm this host's mount path. Do not run init or any "
            "task until it exists."
        ),
        "ffmpeg": False,
        "ffmpeg_detail": "missing: ffprobe, ffmpeg",
        "qbit_env": False,
        "qbit_env_source": None,
        "qbit_mount": False,
        "qbit_mount_source": None,
        "share_env": False,
        "errors": [],
    }


def test_needs_init(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    root.mkdir()
    (root / "alpha").mkdir()
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    code, payload = _run(capsys)
    assert code == 1
    assert payload == {
        "state": "needs_init",
        "runtime_root": str(root),
        "resolved_from": "real_env",
        "context_file": str(root / ".media-curator" / "CONTEXT.md"),
        "top_level_dirs": [],
        "message": (
            f"{root} has no .media-curator/ directory. Ask the user: create a new runtime "
            "data root at this path, or use another path. Recommended default: place "
            ".media-curator/ under the library root (the media share root), e.g. "
            "<library root>/.media-curator/. Create only after the user confirms: run "
            f"init --runtime-root {root}."
        ),
        "ffmpeg": False,
        "ffmpeg_detail": "missing: ffprobe, ffmpeg",
        "qbit_env": False,
        "qbit_env_source": None,
        "qbit_mount": False,
        "qbit_mount_source": None,
        "share_env": False,
        "errors": [],
    }


def test_needs_context_missing_and_template(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    root.mkdir()
    for name in ("zeta", "Alpha", ".hidden"):
        (root / name).mkdir()
    (root / "note.txt").write_text("file", encoding="utf-8")
    meta = root / ".media-curator"
    meta.mkdir()
    context = meta / "CONTEXT.md"
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    message = (
        f"CONTEXT.md at {context} is missing or still has the STATUS: template line. "
        "Ask the user about every entry in top_level_dirs: which Destination value it "
        "serves, or that it is not a library. Never infer from a name. Write the answers "
        "into Environment, then remove the STATUS: template line only after the user "
        "approves. Missing file: run init --runtime-root "
        f"{root} first. Start no task before this is done."
    )

    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "needs_context"
    assert payload["context_file"] == str(context)
    assert payload["top_level_dirs"] == ["Alpha", "zeta"]
    assert payload["message"] == message

    context.write_text("# context\nSTATUS: template — fill this in\n", encoding="utf-8")
    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "needs_context"
    assert payload["top_level_dirs"] == ["Alpha", "zeta"]
    assert payload["message"] == message


def test_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    root.mkdir()
    meta = root / ".media-curator"
    meta.mkdir()
    context = meta / "CONTEXT.md"
    context.write_text("# context\n## Environment\n", encoding="utf-8")
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    code, payload = _run(capsys)
    assert code == 0
    assert payload == {
        "state": "ready",
        "runtime_root": str(root),
        "resolved_from": "real_env",
        "context_file": str(context),
        "top_level_dirs": [],
        "message": (
            "Host is ready. Report the observed state and suggest one next step. Write "
            "nothing before the user approves."
        ),
        "ffmpeg": False,
        "ffmpeg_detail": "missing: ffprobe, ffmpeg",
        "qbit_env": False,
        "qbit_env_source": None,
        "qbit_mount": False,
        "qbit_mount_source": None,
        "share_env": False,
        "errors": [],
    }


def test_preflight_is_read_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "empty"
    root.mkdir()
    before = _tree(root)
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "needs_init"
    assert _tree(root) == before
    assert not (root / ".media-curator").exists()


def test_probe_fields_report_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    meta = root / ".media-curator"
    meta.mkdir(parents=True)
    (meta / "CONTEXT.md").write_text("# context\n## Environment\n", encoding="utf-8")
    (meta / ".env").write_text("MC_NOTION_TOKEN=t\n", encoding="utf-8")
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    monkeypatch.setattr(
        "media_curator.preflight.shutil.which",
        lambda name: f"/usr/bin/{name}" if name in ("ffprobe", "ffmpeg") else None,
    )

    code, payload = _run(capsys)

    assert code == 0
    assert payload["state"] == "ready"
    assert payload["ffmpeg"] is True
    assert payload["ffmpeg_detail"] == "available"
    assert payload["share_env"] is True
    assert payload["qbit_env"] is False


@pytest.mark.parametrize(
    ("present", "missing"),
    [("ffprobe", "ffmpeg"), ("ffmpeg", "ffprobe")],
)
def test_ffmpeg_probe_requires_both_binaries(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    present: str,
    missing: str,
) -> None:
    root = tmp_path / "media"
    root.mkdir()
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    monkeypatch.setattr(
        "media_curator.preflight.shutil.which",
        lambda name: f"/usr/bin/{name}" if name == present else None,
    )

    _, payload = _run(capsys)

    assert payload["ffmpeg"] is False
    assert payload["ffmpeg_detail"] == f"missing: {missing}"


def test_qbit_mount_probe_resolves_from_env(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    meta = root / ".media-curator"
    meta.mkdir(parents=True)
    (meta / "CONTEXT.md").write_text("# context\n## Environment\n", encoding="utf-8")
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    monkeypatch.setenv("MC_QBIT_MOUNT", str(tmp_path / "downloads"))

    code, payload = _run(capsys)

    assert code == 0
    assert payload["qbit_mount"] is True
    assert payload["qbit_mount_source"] == "environment"
    assert payload["state"] == "ready"


def test_qbit_mount_probe_resolves_from_share_env(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    meta = root / ".media-curator"
    meta.mkdir(parents=True)
    (meta / "CONTEXT.md").write_text("# context\n## Environment\n", encoding="utf-8")
    (meta / ".env").write_text("MC_QBIT_MOUNT=/mnt/downloads\n", encoding="utf-8")
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))

    code, payload = _run(capsys)

    assert code == 0
    assert payload["qbit_mount"] is True
    assert payload["qbit_mount_source"] == "share env"


def test_qbit_env_resolvable_from_share_env(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    meta = root / ".media-curator"
    meta.mkdir(parents=True)
    (meta / ".env").write_text("MC_QBIT_URL=http://qb:8080\n", encoding="utf-8")
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))

    code, payload = _run(capsys)

    assert code == 1
    assert payload["state"] == "needs_context"
    assert payload["qbit_env"] is True
    assert payload["qbit_env_source"] == "share env"
    assert payload["share_env"] is True


def test_preflight_probe_false_when_share_env_unreadable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    (root / ".media-curator" / ".env").mkdir(parents=True)
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))

    code, payload = _run(capsys)

    assert code == 1
    assert payload["share_env"] is False
