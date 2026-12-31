"""Tests for the read-only ``preflight`` command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import media_curator.config as config
import media_curator.preflight as preflight
from media_curator.cli import main

_SECRET_ENV = (
    "MC_NOTION_TOKEN",
    "MC_NOTION_DATA_SOURCE_ID",
    "MC_QBIT_URL",
    "MC_QBIT_AUTH",
    "MC_QBIT_API_KEY",
    "MC_QBIT_USER",
    "MC_QBIT_PASSWORD",
    "MC_QBIT_PROXY_USER",
    "MC_QBIT_PROXY_PASSWORD",
)
_DEAD_ENV = ("MC_RUNTIME_ROOT", "MC_QBIT_MOUNT", "MC_ENV_FILE")


@pytest.fixture(autouse=True)
def _isolated_preflight_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (*_SECRET_ENV, *_DEAD_ENV):
        monkeypatch.delenv(name, raising=False)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(
        config, "config_path", lambda: tmp_path / "home" / "media-curator" / "config.json"
    )
    monkeypatch.setattr("media_curator.preflight.shutil.which", lambda _name: None)


def _write_config(tmp_path: Path, data: dict[str, Any]) -> Path:
    path = tmp_path / "home" / "media-curator" / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _run(capsys: pytest.CaptureFixture[str], *extra: str) -> tuple[int, dict[str, Any]]:
    code = main(["preflight", *extra])
    payload = json.loads(capsys.readouterr().out)
    return code, payload


def _ready_root(tmp_path: Path) -> Path:
    root = tmp_path / "media"
    meta = root / ".media-curator"
    meta.mkdir(parents=True)
    (meta / "CONTEXT.md").write_text("# media-curator context\n\n## Notes\n", encoding="utf-8")
    return root


def _tree(root: Path) -> dict[str, bytes | None]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


def _setup_suffix(*items: str) -> str:
    return f" Setup incomplete. Ask the user for: {', '.join(items)} before any task."


_ALL_ITEMS = (
    "MC_NOTION_TOKEN (real env or share env)",
    "MC_NOTION_DATA_SOURCE_ID (real env or share env)",
    "MC_QBIT_URL (real env or share env)",
    "qbit_mount (config.json)",
    "qbit_root (config.json)",
)


def _complete_ready_setup(tmp_path: Path, root: Path) -> None:
    qbit_mount = tmp_path / "downloads"
    qbit_mount.mkdir(exist_ok=True)
    _write_config(
        tmp_path,
        {"runtime_root": str(root), "qbit_mount": str(qbit_mount), "qbit_root": "/downloads"},
    )
    (root / ".media-curator" / ".env").write_text(
        "MC_NOTION_TOKEN=t\nMC_NOTION_DATA_SOURCE_ID=ds\nMC_QBIT_URL=http://qb:8080\n",
        encoding="utf-8",
    )


def test_no_runtime_root(capsys: pytest.CaptureFixture[str]) -> None:
    code, payload = _run(capsys)
    assert code == 1
    assert payload == {
        "state": "no_runtime_root",
        "message": (
            "runtime_root is not set in config.json on this host. Ask the user: set up a new "
            "runtime data root, or use an existing one. Recommended default: place "
            ".media-curator/ under the library root (the media share root), e.g. "
            "<library root>/.media-curator/. Then ask for the share root path as this host "
            "mounts it. Then run: init --runtime-root <path>. Never guess the path. Point the "
            "user at the share env file and line; the user types each secret there."
        ),
        "runtime_root": None,
        "runtime_root_source": None,
        "context": None,
        "top_level_dirs": [],
        "config": None,
        "capabilities": {"ffmpeg": {"ok": False, "detail": "missing: ffprobe, ffmpeg"}},
        "errors": [],
    }


def test_dead_env_variables_are_ignored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "media"
    root.mkdir()
    for name in _DEAD_ENV:
        monkeypatch.setenv(name, str(tmp_path / "elsewhere"))
    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "no_runtime_root"
    assert payload["runtime_root"] is None


def test_config_json_resolves_runtime_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "media"
    root.mkdir()
    _write_config(tmp_path, {"runtime_root": str(root)})
    _, payload = _run(capsys)
    assert payload["runtime_root_source"] == "config"
    assert payload["runtime_root"] == config.normalize_path(root)


def test_flag_overrides_config_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    configured = tmp_path / "configured"
    configured.mkdir()
    flagged = tmp_path / "flagged"
    flagged.mkdir()
    _write_config(tmp_path, {"runtime_root": str(configured)})
    _, payload = _run(capsys, "--runtime-root", str(flagged))
    assert payload["runtime_root_source"] == "flag"
    assert payload["runtime_root"] == config.normalize_path(flagged)


def test_runtime_root_missing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    missing = tmp_path / "missing"
    _write_config(tmp_path, {"runtime_root": str(missing)})
    code, payload = _run(capsys)
    assert code == 1
    missing_text = config.normalize_path(missing)
    assert payload == {
        "state": "runtime_root_missing",
        "message": (
            f"runtime_root={missing_text} (from config) is not an existing directory on this host. "
            "Ask the user to confirm this host's mount path. Do not run init or any task until "
            f"it exists.{_setup_suffix(*_ALL_ITEMS)}"
        ),
        "runtime_root": missing_text,
        "runtime_root_source": "config",
        "context": None,
        "top_level_dirs": [],
        "config": {
            "ok": False,
            "missing": [
                "MC_NOTION_TOKEN (real env or share env)",
                "MC_NOTION_DATA_SOURCE_ID (real env or share env)",
                "MC_QBIT_URL (real env or share env)",
                "qbit_mount (config.json)",
                "qbit_root (config.json)",
            ],
        },
        "capabilities": {"ffmpeg": {"ok": False, "detail": "missing: ffprobe, ffmpeg"}},
        "errors": [],
    }


def test_needs_init(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "media"
    root.mkdir()
    (root / "alpha").mkdir()
    _write_config(tmp_path, {"runtime_root": str(root)})
    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "needs_init"
    root_text = config.normalize_path(root)
    assert payload["message"] == (
        f"{root_text} has no .media-curator/ directory. Ask the user: create a new runtime "
        "data root at this path, or use another path. Recommended default: place "
        ".media-curator/ under the library root (the media share root), e.g. "
        "<library root>/.media-curator/. Create only after the user confirms: run "
        f"init --runtime-root {root_text}.{_setup_suffix(*_ALL_ITEMS)}"
    )
    assert payload["runtime_root_source"] == "config"
    assert payload["context"] == {
        "path": config.normalize_path(root / ".media-curator" / "CONTEXT.md"),
        "filled": False,
    }
    assert payload["top_level_dirs"] == []
    assert payload["config"]["ok"] is False


def test_needs_context_missing_and_template(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "media"
    root.mkdir()
    for name in ("zeta", "Alpha", ".hidden"):
        (root / name).mkdir()
    (root / "note.txt").write_text("file", encoding="utf-8")
    meta = root / ".media-curator"
    meta.mkdir()
    context = meta / "CONTEXT.md"
    _write_config(tmp_path, {"runtime_root": str(root)})
    context_text = config.normalize_path(context)
    root_text = config.normalize_path(root)
    message = (
        f"CONTEXT.md at {context_text} is missing or still has the STATUS: template line. "
        "Ask the user about any names to add under Ignored and any notes to add under Notes; "
        "remove the STATUS: template line only after the user approves. Missing file: "
        f"run init --runtime-root {root_text} first. Start no task before this is done."
        f"{_setup_suffix(*_ALL_ITEMS)}"
    )

    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "needs_context"
    assert payload["context"] == {"path": context_text, "filled": False}
    assert payload["top_level_dirs"] == ["Alpha", "zeta"]
    assert payload["message"] == message

    context.write_text("# context\nSTATUS: template — fill this in\n", encoding="utf-8")
    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "needs_context"
    assert payload["context"] == {"path": context_text, "filled": False}
    assert payload["top_level_dirs"] == ["Alpha", "zeta"]
    assert payload["message"] == message


def test_ready_with_missing_items_is_ask_blocking(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _ready_root(tmp_path)
    qbit_mount = tmp_path / "downloads"
    qbit_mount.mkdir()
    _write_config(
        tmp_path,
        {"runtime_root": str(root), "qbit_mount": str(qbit_mount), "qbit_root": "/downloads"},
    )
    (root / ".media-curator" / ".env").write_text(
        "MC_NOTION_TOKEN=t\nMC_QBIT_URL=http://qb:8080\n", encoding="utf-8"
    )

    code, payload = _run(capsys)

    assert code == 1
    assert payload["state"] == "ready"
    assert payload["config"] == {
        "ok": False,
        "missing": ["MC_NOTION_DATA_SOURCE_ID (real env or share env)"],
    }
    assert payload["message"] == (
        "Host is ready. Report the observed state and suggest one next step. Write "
        "nothing before the user approves."
        + _setup_suffix("MC_NOTION_DATA_SOURCE_ID (real env or share env)")
    )
    assert "MC_NOTION_DATA_SOURCE_ID (real env or share env)" in payload["message"]


def test_ready_with_qbit_mount_only_missing_appends_item(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _ready_root(tmp_path)
    _write_config(tmp_path, {"runtime_root": str(root)})

    code, payload = _run(capsys)

    assert code == 1
    assert payload["state"] == "ready"
    assert payload["message"].endswith(_setup_suffix(*_ALL_ITEMS))


def test_ready_payload(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    del monkeypatch
    root = _ready_root(tmp_path)
    context = root / ".media-curator" / "CONTEXT.md"
    qbit_mount = tmp_path / "downloads"
    qbit_mount.mkdir()
    _write_config(
        tmp_path,
        {"runtime_root": str(root), "qbit_mount": str(qbit_mount), "qbit_root": "/downloads"},
    )
    (root / ".media-curator" / ".env").write_text(
        "MC_NOTION_TOKEN=t\nMC_NOTION_DATA_SOURCE_ID=d\nMC_QBIT_URL=http://qb:8080\n",
        encoding="utf-8",
    )
    code, payload = _run(capsys)
    assert code == 0
    assert payload == {
        "state": "ready",
        "message": (
            "Host is ready. Report the observed state and suggest one next step. Write "
            "nothing before the user approves."
        ),
        "runtime_root": config.normalize_path(root),
        "runtime_root_source": "config",
        "context": {"path": config.normalize_path(context), "filled": True},
        "top_level_dirs": [],
        "config": {"ok": True, "missing": []},
        "capabilities": {"ffmpeg": {"ok": False, "detail": "missing: ffprobe, ffmpeg"}},
        "errors": [],
    }


def test_preflight_is_read_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "empty"
    root.mkdir()
    before = _tree(root)
    _write_config(tmp_path, {"runtime_root": str(root)})
    code, payload = _run(capsys)
    assert code == 1
    assert payload["state"] == "needs_init"
    assert _tree(root) == before
    assert not (root / ".media-curator").exists()


def test_real_env_wins_over_share_env(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _ready_root(tmp_path)
    qbit_mount = tmp_path / "downloads"
    qbit_mount.mkdir()
    _write_config(
        tmp_path,
        {"runtime_root": str(root), "qbit_mount": str(qbit_mount), "qbit_root": "/downloads"},
    )
    monkeypatch.setenv("MC_NOTION_TOKEN", "real")
    (root / ".media-curator" / ".env").write_text(
        "MC_NOTION_TOKEN=share\nMC_NOTION_DATA_SOURCE_ID=d\nMC_QBIT_URL=http://qb:8080\n",
        encoding="utf-8",
    )
    _, payload = _run(capsys)
    assert payload["config"] == {"ok": True, "missing": []}


def test_share_env_supplies_missing_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _ready_root(tmp_path)
    qbit_mount = tmp_path / "downloads"
    qbit_mount.mkdir()
    _write_config(
        tmp_path,
        {"runtime_root": str(root), "qbit_mount": str(qbit_mount), "qbit_root": "/downloads"},
    )
    (root / ".media-curator" / ".env").write_text(
        "MC_NOTION_TOKEN=t\nMC_NOTION_DATA_SOURCE_ID=d\nMC_QBIT_URL=http://qb:8080\n",
        encoding="utf-8",
    )
    assert _run(capsys)[0] == 0


def test_share_env_unreadable_detail_in_missing_items(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _ready_root(tmp_path)
    (root / ".media-curator" / ".env").mkdir()
    _write_config(tmp_path, {"runtime_root": str(root)})
    _, payload = _run(capsys)
    assert payload["config"]["missing"] == [
        "MC_NOTION_TOKEN (real env or share env): share env unreadable",
        "MC_NOTION_DATA_SOURCE_ID (real env or share env): share env unreadable",
        "MC_QBIT_URL (real env or share env): share env unreadable",
        "qbit_mount (config.json)",
        "qbit_root (config.json)",
    ]


def test_qbit_mount_missing_and_not_a_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _ready_root(tmp_path)
    _write_config(tmp_path, {"runtime_root": str(root)})
    _, payload = _run(capsys)
    assert "qbit_mount (config.json)" in payload["config"]["missing"]

    missing_dir = tmp_path / "not-a-dir"
    _write_config(tmp_path, {"runtime_root": str(root), "qbit_mount": str(missing_dir)})
    _, payload = _run(capsys)
    assert (
        f"qbit_mount (config.json): not a directory: {config.normalize_path(missing_dir)}"
        in payload["config"]["missing"]
    )


def test_qbit_root_missing_and_no_directory_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _ready_root(tmp_path)
    qbit_mount = tmp_path / "downloads"
    qbit_mount.mkdir()
    _write_config(tmp_path, {"runtime_root": str(root), "qbit_mount": str(qbit_mount)})
    (root / ".media-curator" / ".env").write_text(
        "MC_NOTION_TOKEN=t\nMC_NOTION_DATA_SOURCE_ID=d\nMC_QBIT_URL=http://qb:8080\n",
        encoding="utf-8",
    )
    _, payload = _run(capsys)
    assert payload["config"]["missing"] == ["qbit_root (config.json)"]

    _write_config(
        tmp_path,
        {
            "runtime_root": str(root),
            "qbit_mount": str(qbit_mount),
            "qbit_root": "/not/a/host/dir/",
        },
    )
    code, payload = _run(capsys)
    assert code == 0
    assert payload["config"] == {"ok": True, "missing": []}


def test_probe_fields_report_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _ready_root(tmp_path)
    qbit_mount = tmp_path / "downloads"
    qbit_mount.mkdir()
    _write_config(
        tmp_path,
        {"runtime_root": str(root), "qbit_mount": str(qbit_mount), "qbit_root": "/downloads"},
    )
    (root / ".media-curator" / ".env").write_text(
        "MC_NOTION_TOKEN=t\nMC_NOTION_DATA_SOURCE_ID=d\nMC_QBIT_URL=http://qb:8080\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "media_curator.preflight.shutil.which",
        lambda name: f"/usr/bin/{name}" if name in ("ffprobe", "ffmpeg") else None,
    )

    code, payload = _run(capsys)

    assert code == 0
    assert payload["state"] == "ready"
    assert payload["capabilities"] == {"ffmpeg": {"ok": True}}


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
    _write_config(tmp_path, {"runtime_root": str(root)})
    monkeypatch.setattr(
        "media_curator.preflight.shutil.which",
        lambda name: f"/usr/bin/{name}" if name == present else None,
    )

    _, payload = _run(capsys)

    assert payload["capabilities"]["ffmpeg"] == {"ok": False, "detail": f"missing: {missing}"}


def test_live_adds_notion_and_qbittorrent_capabilities(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _ready_root(tmp_path)
    _complete_ready_setup(tmp_path, root)
    monkeypatch.setattr(preflight, "_notion_ping", lambda _secret: "ok")
    monkeypatch.setattr(preflight, "_qbit_ping", lambda _secret: "ok")

    code, payload = _run(capsys, "--live")

    assert code == 0
    assert set(payload["capabilities"]) == {"ffmpeg", "notion", "qbittorrent"}
    assert payload["capabilities"]["notion"] == {"ok": True}
    assert payload["capabilities"]["qbittorrent"] == {"ok": True}
    # Without --live the live keys are absent.
    _, plain = _run(capsys)
    assert set(plain["capabilities"]) == {"ffmpeg"}


def test_live_reports_ping_failure_detail(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _ready_root(tmp_path)
    _complete_ready_setup(tmp_path, root)

    def fail_notion(_secret: object) -> str:
        raise ValueError("401 Unauthorized")

    def fail_qbit(_secret: object) -> str:
        raise ValueError("connection refused")

    monkeypatch.setattr(preflight, "_notion_ping", fail_notion)
    monkeypatch.setattr(preflight, "_qbit_ping", fail_qbit)

    code, payload = _run(capsys, "--live")

    assert code == 0
    assert payload["capabilities"]["notion"] == {"ok": False, "detail": "401 Unauthorized"}
    assert payload["capabilities"]["qbittorrent"] == {"ok": False, "detail": "connection refused"}


def test_live_pings_read_share_env_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _ready_root(tmp_path)
    _complete_ready_setup(tmp_path, root)
    seen: dict[str, Any] = {}

    class FakeNotion:
        def __init__(self, config: Any) -> None:
            seen["notion_token"] = config.token

        def query_data_source(self, data_source_id: str, **kwargs: Any) -> dict[str, Any]:
            seen["notion_ds"] = data_source_id
            return {}

    class FakeQBit:
        def __init__(self, config: Any) -> None:
            seen["qbit_url"] = config.base_url

        def torrents(self) -> list[Any]:
            return []

    monkeypatch.setattr(preflight, "NotionClient", FakeNotion)
    monkeypatch.setattr(preflight, "QBitClient", FakeQBit)

    code, payload = _run(capsys, "--live")

    assert code == 0
    assert seen == {"notion_token": "t", "notion_ds": "ds", "qbit_url": "http://qb:8080"}
    assert payload["capabilities"]["notion"] == {"ok": True}
    assert payload["capabilities"]["qbittorrent"] == {"ok": True}


def test_no_runtime_root_message_points_at_share_env(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, payload = _run(capsys)
    assert "never ask the user to write an env file by hand" not in payload["message"].lower()
    assert "share env" in payload["message"]
    assert "user types" in payload["message"]
