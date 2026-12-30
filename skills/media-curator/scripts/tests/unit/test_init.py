"""Tests for the ``init`` setup command and ``run_init``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import media_curator.cli as cli
import media_curator.config as config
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
    "MC_RUNTIME_ROOT",
    "MC_QBIT_MOUNT",
    "MC_ENV_FILE",
)

_SYNC_ENV = {
    "MC_NOTION_TOKEN": "token",
    "MC_NOTION_DATA_SOURCE_ID": "data-source-1",
    "MC_QBIT_URL": "http://localhost:8080",
}


@pytest.fixture(autouse=True)
def _isolated_media_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate env and redirect per-host config to tmp_path."""
    for name in _MC_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        config, "config_path", lambda: tmp_path / "home" / "media-curator" / "config.json"
    )
    monkeypatch.chdir(tmp_path)


def _set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in _SYNC_ENV.items():
        monkeypatch.setenv(name, value)


def _runtime_root(tmp_path: Path) -> Path:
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


def test_missing_runtime_root_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    missing = tmp_path / "absent"

    assert main(["init", "--runtime-root", str(missing)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"]
    assert "runtime_root" in payload["errors"][0]
    assert str(missing) in payload["errors"][0]
    assert _checks(payload)["runtime_root"]["ok"] is False
    assert payload["layout"]["top_level_dirs"] == []


def test_init_creates_dirs_idempotently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)

    assert main(["init", "--runtime-root", str(root)]) == 0
    first = json.loads(capsys.readouterr().out)
    checks = _checks(first)
    assert checks["jobs_dir"]["ok"] is True
    assert checks["jobs_dir"]["detail"].startswith("created")
    assert checks["staging_dir"]["detail"].startswith("created")
    assert (root / ".media-curator" / "jobs").is_dir()
    assert (root / ".media-curator" / "staging").is_dir()
    assert first["errors"] == []

    assert main(["init", "--runtime-root", str(root)]) == 0
    second = json.loads(capsys.readouterr().out)
    checks = _checks(second)
    assert checks["jobs_dir"]["detail"].startswith("already present")
    assert checks["staging_dir"]["detail"].startswith("already present")


def test_context_file_created_from_template_and_left_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    target = root / ".media-curator" / "CONTEXT.md"

    assert main(["init", "--runtime-root", str(root)]) == 0
    first = json.loads(capsys.readouterr().out)
    assert _checks(first)["context_file"]["detail"].startswith("created")
    assert target.is_file()
    template = _context_template.read_text(encoding="utf-8")
    assert target.read_text(encoding="utf-8") == template
    assert "## Environment" in template
    assert "share_root" not in template

    target.write_text("user-written entry\n", encoding="utf-8")
    assert main(["init", "--runtime-root", str(root)]) == 0
    second = json.loads(capsys.readouterr().out)
    assert _checks(second)["context_file"]["detail"].startswith("already present")
    assert target.read_text(encoding="utf-8") == "user-written entry\n"


def test_layout_reports_resolved_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    movies = root / "movies"
    movies.mkdir()

    assert (
        main(
            [
                "init",
                "--runtime-root",
                str(root),
                "--library-root",
                "電影=movies",
            ]
        )
        == 0
    )

    layout = json.loads(capsys.readouterr().out)["layout"]
    assert Path(layout["job_files"]) == (root / ".media-curator" / "jobs").resolve()
    assert layout["staging_pattern"] == (
        (root / ".media-curator" / "staging").resolve().as_posix() + "/<job_id>/"
    )
    composed = config.normalize_path(root.resolve() / "movies")
    assert layout["library_roots"] == {"電影": [composed]}


def test_repeated_library_root_key_appends_in_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    first = root / "first"
    first.mkdir()
    second = root / "second"
    second.mkdir()

    assert (
        main(
            [
                "init",
                "--runtime-root",
                str(root),
                "--library-root",
                "電影=first",
                "--library-root",
                "電影=second",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["layout"]["library_roots"] == {
        "電影": [
            config.normalize_path(root.resolve() / "first"),
            config.normalize_path(root.resolve() / "second"),
        ]
    }
    checks = [check for check in payload["checks"] if check["name"] == "library_root:電影"]
    assert len(checks) == 2
    assert all(check["ok"] for check in checks)


def test_repeated_library_root_key_missing_path_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    present = root / "present"
    present.mkdir()

    assert (
        main(
            [
                "init",
                "--runtime-root",
                str(root),
                "--library-root",
                "電影=present",
                "--library-root",
                "電影=missing",
            ]
        )
        == 1
    )

    payload = json.loads(capsys.readouterr().out)
    missing_display = config.normalize_path(root.resolve() / "missing")
    assert any("電影" in error and missing_display in error for error in payload["errors"])
    assert payload["layout"]["library_roots"]["電影"] == [
        config.normalize_path(root.resolve() / "present"),
        missing_display,
    ]


def test_init_discovers_top_level_dirs_sorted_and_skips_hidden(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    for name in ("zeta", "Alpha", ".secret"):
        (root / name).mkdir()
    (root / "file.txt").write_text("x", encoding="utf-8")

    assert main(["init", "--runtime-root", str(root)]) == 0

    layout = json.loads(capsys.readouterr().out)["layout"]
    assert layout["top_level_dirs"] == ["Alpha", "zeta"]


def test_missing_library_root_reports_key_and_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)

    assert (
        main(
            [
                "init",
                "--runtime-root",
                str(root),
                "--library-root",
                "劇集=missing-library",
            ]
        )
        == 1
    )

    payload = json.loads(capsys.readouterr().out)
    missing_display = config.normalize_path(root.resolve() / "missing-library")
    assert any("劇集" in error and missing_display in error for error in payload["errors"])
    assert _checks(payload)["library_root:劇集"]["ok"] is False


def test_missing_env_lists_all_names(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _runtime_root(tmp_path)

    assert main(["init", "--runtime-root", str(root)]) == 1

    payload = json.loads(capsys.readouterr().out)
    for name in _SYNC_ENV:
        assert any(name in error for error in payload["errors"])
        assert _checks(payload)[f"env:{name}"]["ok"] is False


def test_live_ping_success_with_fakes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    notion = FakeNotion()
    qbit = FakeQBit()
    monkeypatch.setattr(cli, "_notion_client", lambda: notion)
    monkeypatch.setattr(cli, "_qbit_client", lambda: qbit)
    monkeypatch.setattr(init_mod, "probe_available", lambda: True)

    assert main(["init", "--runtime-root", str(root), "--live"]) == 0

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
    root = _runtime_root(tmp_path)
    monkeypatch.setattr(
        cli, "_notion_client", lambda: FakeNotion(NotionError("notion unreachable"))
    )
    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeQBit(RuntimeError("qbit refused")))

    assert main(["init", "--runtime-root", str(root), "--live"]) == 1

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
    root = _runtime_root(tmp_path)
    monkeypatch.setattr(cli, "_notion_client", lambda: pytest.fail("client requested"))
    monkeypatch.setattr(cli, "_qbit_client", lambda: pytest.fail("client requested"))

    assert main(["init", "--runtime-root", str(root), "--live"]) == 1

    payload = json.loads(capsys.readouterr().out)
    for name in _SYNC_ENV:
        assert any(name in error for error in payload["errors"])


def test_ffmpeg_absent_is_report_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    monkeypatch.setattr(init_mod, "probe_available", lambda: False)

    assert main(["init", "--runtime-root", str(root)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == []
    assert _checks(payload)["ffmpeg"]["ok"] is False


def test_ffmpeg_check_can_be_skipped(tmp_path: Path) -> None:
    root = _runtime_root(tmp_path)

    report = run_init(root, {}, ffmpeg_check=False)

    assert "ffmpeg" not in {check["name"] for check in report.checks}


@pytest.mark.parametrize("value", ["電影", "電影=", "=/path", "=path", ""])
def test_malformed_library_root_is_usage_error(
    value: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["init", "--runtime-root", str(tmp_path), "--library-root", value])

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
    root = _runtime_root(tmp_path)

    assert main(["init", "--runtime-root", str(root), "--live"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert any("qBittorrent client not built" in e for e in payload["errors"]), payload["errors"]


def _config_file(tmp_path: Path) -> Path:
    return tmp_path / "home" / "media-curator" / "config.json"


def test_init_seeds_config_and_share_env_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    config_file = _config_file(tmp_path)
    share = root / ".media-curator" / ".env"

    assert main(["init", "--runtime-root", str(root)]) == 0

    assert json.loads(config_file.read_text(encoding="utf-8")) == {
        "runtime_root": config.normalize_path(root.resolve())
    }
    share_text = share.read_text(encoding="utf-8")
    assert "MC_NOTION_TOKEN=" in share_text
    assert "MC_RUNTIME_ROOT=" not in share_text
    payload = json.loads(capsys.readouterr().out)
    checks = _checks(payload)
    assert checks["runtime_root"]["ok"] is True
    assert checks["qbit_mount"]["ok"] is False
    assert checks["env_share"]["ok"] is True
    assert "env_runtime_root_in_share" not in checks


def test_init_config_existing_mismatch_is_report_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    config_file = _config_file(tmp_path)
    config_file.parent.mkdir(parents=True)
    original = json.dumps({"runtime_root": "/elsewhere", "custom": "keep"})
    config_file.write_text(original, encoding="utf-8")

    assert main(["init", "--runtime-root", str(root)]) == 0

    payload = json.loads(capsys.readouterr().out)
    root_check = _checks(payload)["runtime_root"]
    assert root_check["ok"] is False
    assert root_check["detail"] == "differs: /elsewhere"
    assert payload["errors"] == []
    assert config_file.read_text(encoding="utf-8") == original


def test_init_config_merge_preserves_unknown_keys(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    mount = tmp_path / "downloads"
    config_file = _config_file(tmp_path)
    config_file.parent.mkdir(parents=True)
    config_file.write_text(json.dumps({"custom": "keep"}), encoding="utf-8")

    assert main(["init", "--runtime-root", str(root), "--qbit-mount", str(mount)]) == 0

    assert json.loads(config_file.read_text(encoding="utf-8")) == {
        "custom": "keep",
        "runtime_root": config.normalize_path(root.resolve()),
        "qbit_mount": config.normalize_path(mount.resolve()),
    }


def test_init_share_env_with_runtime_root_is_report_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    share = root / ".media-curator" / ".env"
    share.parent.mkdir(parents=True)
    content = "MC_NOTION_TOKEN=keep\nMC_RUNTIME_ROOT=/elsewhere\n"
    share.write_text(content, encoding="utf-8")

    assert main(["init", "--runtime-root", str(root)]) == 0

    payload = json.loads(capsys.readouterr().out)
    share_check = _checks(payload)["env_runtime_root_in_share"]
    assert share_check["ok"] is False
    assert share_check["detail"] == "runtime_root belongs in config.json, not the share env"
    assert payload["errors"] == []
    assert share.read_text(encoding="utf-8") == content


def test_init_without_home_skips_config_seed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    monkeypatch.setattr(config, "config_path", lambda: None)

    assert main(["init", "--runtime-root", str(root)]) == 0

    payload = json.loads(capsys.readouterr().out)
    checks = _checks(payload)
    assert checks["runtime_root"]["ok"] is False
    assert checks["qbit_mount"]["ok"] is False
    assert (root / ".media-curator" / ".env").is_file()


def test_init_qbit_mount_seeds_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    mount = tmp_path / "downloads"
    config_file = _config_file(tmp_path)

    assert main(["init", "--runtime-root", str(root), "--qbit-mount", str(mount)]) == 0

    assert json.loads(config_file.read_text(encoding="utf-8"))["qbit_mount"] == (
        config.normalize_path(mount.resolve())
    )
    payload = json.loads(capsys.readouterr().out)
    check = _checks(payload)["qbit_mount"]
    assert check["ok"] is True
    assert "created" in check["detail"]


def test_init_qbit_mount_never_overwrites_existing_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    config_file = _config_file(tmp_path)
    config_file.parent.mkdir(parents=True)
    original = json.dumps({"runtime_root": str(root.resolve()), "qbit_mount": "/elsewhere"})
    config_file.write_text(original, encoding="utf-8")

    assert main(["init", "--runtime-root", str(root), "--qbit-mount", str(tmp_path / "qb")]) == 0

    payload = json.loads(capsys.readouterr().out)
    check = _checks(payload)["qbit_mount"]
    assert check["ok"] is False
    assert check["detail"] == "differs: /elsewhere"
    assert config_file.read_text(encoding="utf-8") == original
    assert payload["errors"] == []


def test_init_qbit_mount_already_present_is_ok(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    mount = tmp_path / "downloads"
    config_file = _config_file(tmp_path)
    config_file.parent.mkdir(parents=True)
    config_file.write_text(
        json.dumps({"runtime_root": str(root.resolve()), "qbit_mount": str(mount.resolve())}),
        encoding="utf-8",
    )

    assert main(["init", "--runtime-root", str(root), "--qbit-mount", str(mount)]) == 0

    check = _checks(json.loads(capsys.readouterr().out))["qbit_mount"]
    assert check["ok"] is True
    assert "already present" in check["detail"]


def test_init_qbit_mount_seeds_missing_key_in_existing_config(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    config_file = _config_file(tmp_path)
    config_file.parent.mkdir(parents=True)
    config_file.write_text(json.dumps({"runtime_root": str(root.resolve())}), encoding="utf-8")

    assert main(["init", "--runtime-root", str(root), "--qbit-mount", str(tmp_path / "qb")]) == 0

    payload = json.loads(capsys.readouterr().out)
    check = _checks(payload)["qbit_mount"]
    assert check["ok"] is True
    assert "created" in check["detail"]
    data = json.loads(config_file.read_text(encoding="utf-8"))
    assert data["qbit_mount"] == config.normalize_path((tmp_path / "qb").resolve())
    assert payload["errors"] == []


def test_init_help_recommends_library_root_runtime(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["init", "--help"])

    assert exc_info.value.code == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "recommended: the library root" in out
    assert ".media-curator/" in out


def test_init_without_flag_uses_config_runtime_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    config_file = _config_file(tmp_path)
    config_file.parent.mkdir(parents=True)
    config_file.write_text(json.dumps({"runtime_root": str(root)}), encoding="utf-8")

    assert main(["init"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["runtime_root"] == config.normalize_path(root)
    assert payload["errors"] == []


def test_init_without_flag_and_without_config_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)

    assert main(["init"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert any("runtime_root" in error for error in payload["errors"])


def test_init_flag_overrides_config_runtime_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    configured = tmp_path / "configured"
    configured.mkdir()
    flagged = _runtime_root(tmp_path)
    config_file = _config_file(tmp_path)
    config_file.parent.mkdir(parents=True)
    config_file.write_text(json.dumps({"runtime_root": str(configured)}), encoding="utf-8")

    assert main(["init", "--runtime-root", str(flagged)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["runtime_root"] == config.normalize_path(flagged)


def test_init_library_root_not_resolved_against_cwd(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    cwd_decoy = tmp_path / "Movies"
    cwd_decoy.mkdir()

    assert main(["init", "--runtime-root", str(root), "--library-root", "電影=Movies"]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert any("電影" in error for error in payload["errors"])

    (root / "Movies").mkdir()
    assert main(["init", "--runtime-root", str(root), "--library-root", "電影=Movies"]) == 0


def test_init_derives_library_roots_from_filled_context(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    (root / "Movies").mkdir()
    meta = root / ".media-curator"
    meta.mkdir()
    (meta / "CONTEXT.md").write_text(
        "# context\n\n## Environment\n\n```\nlibrary_root/電影: Movies\n```\n",
        encoding="utf-8",
    )

    assert main(["init", "--runtime-root", str(root)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["layout"]["library_roots"] == {
        "電影": [config.normalize_path(root.resolve() / "Movies")]
    }


def test_init_context_library_root_missing_composed_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    meta = root / ".media-curator"
    meta.mkdir()
    (meta / "CONTEXT.md").write_text(
        "# context\n\n## Environment\n\n```\nlibrary_root/電影: Nope\n```\n",
        encoding="utf-8",
    )

    assert main(["init", "--runtime-root", str(root)]) == 1

    payload = json.loads(capsys.readouterr().out)
    assert any("電影" in error for error in payload["errors"])


def test_init_explicit_library_root_overrides_context_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    (root / "New").mkdir()
    meta = root / ".media-curator"
    meta.mkdir()
    (meta / "CONTEXT.md").write_text(
        "# context\n\n## Environment\n\n```\nlibrary_root/電影: Missing\n```\n",
        encoding="utf-8",
    )

    assert main(["init", "--runtime-root", str(root), "--library-root", "電影=New"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["layout"]["library_roots"] == {
        "電影": [config.normalize_path(root.resolve() / "New")]
    }


def test_absolute_library_root_is_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_env(monkeypatch)
    root = _runtime_root(tmp_path)
    (root / "Movies").mkdir()

    with pytest.raises(SystemExit) as exc_info:
        main(["init", "--runtime-root", str(root), "--library-root", f"電影={root / 'Movies'}"])

    assert exc_info.value.code == 2
    assert "share-relative" in capsys.readouterr().err
