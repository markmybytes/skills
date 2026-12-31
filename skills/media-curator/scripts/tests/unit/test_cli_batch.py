"""CLI batch integration tests for new flags, subcommands and history recording."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import media_curator.cli as cli
import media_curator.config as config
from media_curator.cli import main
from media_curator.features.inspect import InspectError
from media_curator.features.nfo.api import MappedNFOResult
from media_curator.features.organize.mapped import MappedOrganizeResult
from media_curator.features.organize.movie import MovieOrganizeResult
from media_curator.features.replace import PURE_ADD_NOTE, ReplaceResult
from media_curator.features.subtitles.mapped import MappedSubtitleResult
from media_curator.verification import VerificationResult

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
def _isolated_media_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate env and config.json from the developer's real host setup."""
    for name in _MC_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        config, "config_path", lambda: tmp_path / "home" / "media-curator" / "config.json"
    )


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


def _replace_argv(job: Path, *extra: str) -> list[str]:
    return [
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
        str(job),
        *extra,
    ]


def test_allow_partial_replacement_flag_is_gone(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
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
                "j",
                "--allow-partial-replacement",
            ]
        )

    assert exc_info.value.code == 2
    assert "--allow-partial-replacement" in capsys.readouterr().err


def test_delete_flag_forwarded_as_delete_kwarg(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    captured: dict[str, Any] = {}

    def fake(*_args: Any, **kwargs: Any) -> ReplaceResult:
        captured.update(kwargs)
        return ReplaceResult(destination=Path("dest"))

    monkeypatch.setattr(cli, "replace_candidate", fake)

    assert main(_replace_argv(job_path, "--delete")) == 0
    capsys.readouterr()
    assert captured["delete"] is True
    assert captured["scope"] == "series"

    assert main(_replace_argv(job_path)) == 0
    capsys.readouterr()
    assert captured["delete"] is False


def test_delete_help_text(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["task", "deploy", "replace", "--help"])

    assert exc_info.value.code == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "--delete" in out
    assert "--delete deletes nothing; target-unique files are moved into the backup" in out


def test_season_scope_replace_pure_add_records_show_dir_and_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    show = tmp_path / "Show"
    show.mkdir()
    destination = show / "Season 02"
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    monkeypatch.setattr(
        cli,
        "replace_candidate",
        lambda *_a, **_kw: ReplaceResult(
            destination=destination, backup=None, notes=[PURE_ADD_NOTE]
        ),
    )

    argv = [
        "task",
        "deploy",
        "replace",
        "--candidate-root",
        "c",
        "--target-root",
        str(show),
        "--scope",
        "season",
        "--season",
        "2",
        "--job",
        str(job_path),
    ]
    assert main(argv) == 0
    capsys.readouterr()

    state = _state(job_path)
    assert state["target_root"] == str(show)
    assert state["stage"] == "done"
    entry = state["history"][-1]
    assert entry["task"] == "deploy_replace_pure_add"
    assert str(destination) in entry["detail"]
    assert entry["outcome"] == "ok"


def test_season_scope_replace_normal_records_deploy_replace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    show = tmp_path / "Show"
    show.mkdir()
    destination = show / "Season 02"
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    monkeypatch.setattr(
        cli,
        "replace_candidate",
        lambda *_a, **_kw: ReplaceResult(
            destination=destination,
            backup=show / "Season 02.backup-20261221-000000",
        ),
    )

    argv = [
        "task",
        "deploy",
        "replace",
        "--candidate-root",
        "c",
        "--target-root",
        str(show),
        "--scope",
        "season",
        "--season",
        "2",
        "--job",
        str(job_path),
    ]
    assert main(argv) == 0
    capsys.readouterr()

    state = _state(job_path)
    assert state["target_root"] == str(show)
    assert state["history"][-1]["task"] == "deploy_replace"


def test_replace_payload_includes_notes_and_stays_in_place(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    stays = tmp_path / "Show" / "Season 01"
    monkeypatch.setattr(
        cli,
        "replace_candidate",
        lambda *_a, **_kw: ReplaceResult(
            destination=tmp_path / "dest",
            notes=[f"{stays} stays in place (not moved)"],
            stays_in_place=[stays],
        ),
    )

    assert main(_replace_argv(job_path)) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["stays_in_place"] == [str(stays)]
    assert payload["notes"] == [f"{stays} stays in place (not moved)"]


def test_diff_json_and_read_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a_root = tmp_path / "a"
    b_root = tmp_path / "b"
    a_root.mkdir()
    b_root.mkdir()
    (a_root / "ep.mkv").write_bytes(b"123")
    (b_root / "ep.mkv").write_bytes(b"123456")
    (b_root / "only.mkv").write_bytes(b"x")
    before_a = sorted(p.name for p in a_root.iterdir())
    before_b = sorted(p.name for p in b_root.iterdir())

    assert main(["diff", str(a_root), str(b_root)]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["a_root"] == str(a_root)
    assert payload["b_root"] == str(b_root)
    statuses = {entry["path"]: entry["status"] for entry in payload["files"]}
    assert statuses == {"ep.mkv": "diff", "only.mkv": "only_b"}
    assert payload["verdict"] == "subset"
    assert sorted(p.name for p in a_root.iterdir()) == before_a
    assert sorted(p.name for p in b_root.iterdir()) == before_b


def test_diff_missing_root_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["diff", str(tmp_path / "absent"), str(tmp_path)]) == 1
    assert json.loads(capsys.readouterr().out)["errors"]


def test_qbittorrent_files_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    files = [
        {"index": 0, "path": "a.mkv", "size": 10, "priority": 1},
        {"index": 1, "path": "b.txt", "size": 2, "priority": 0},
    ]
    captured: dict[str, Any] = {}

    class FakeClient:
        def torrent_files(self, torrent_hash: str) -> list[dict[str, Any]]:
            captured["hash"] = torrent_hash
            return files

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())

    assert main(["qbittorrent", "files", "abc123"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert captured["hash"] == "abc123"
    assert payload["hash"] == "abc123"
    assert payload["files"] == files
    assert payload["summary"] == {"selected": 1, "total": 2}


def test_qbittorrent_files_requires_url(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["qbittorrent", "files", "abc123"]) == 1
    assert "MC_QBIT_URL" in json.loads(capsys.readouterr().out)["errors"][0]


def test_qbittorrent_export_dry_run_prints_plan_without_writing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "release.torrent"
    monkeypatch.setattr(cli, "_qbit_client", lambda: pytest.fail("client requested"))

    assert main(["qbittorrent", "export", "abc", str(destination), "--dry-run"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["hash"] == "abc"
    assert payload["planned"] == {"exported": str(destination)}
    assert not destination.exists()


def test_qbittorrent_export_help_lists_dry_run(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["qbittorrent", "export", "--help"])

    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "--dry-run" in out
    assert "--archive-dir" in out


def test_qbittorrent_export_archives_identical_bytes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "release.torrent"
    archive_dir = tmp_path / "runtime" / ".media-curator" / "torrents"

    class FakeClient:
        def export_torrent(self, torrent_hash: str, output: Path) -> None:
            output.write_bytes(f"torrent:{torrent_hash}".encode())

    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeClient())
    torrent_hash = "0123456789abcdef"

    assert (
        main(
            [
                "qbittorrent",
                "export",
                torrent_hash,
                str(destination),
                "--archive-dir",
                str(archive_dir),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    archived = archive_dir / f"{torrent_hash[:12]}.torrent"
    assert payload["exported"] == str(destination)
    assert payload["archived"] == str(archived)
    assert archived.read_bytes() == destination.read_bytes()


def test_qbittorrent_export_archive_dry_run_lists_both_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "release.torrent"
    archive_dir = tmp_path / "torrents"
    monkeypatch.setattr(cli, "_qbit_client", lambda: pytest.fail("client requested"))

    assert (
        main(
            [
                "qbittorrent",
                "export",
                "0123456789abcdef",
                str(destination),
                "--archive-dir",
                str(archive_dir),
                "--dry-run",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["planned"]["exported"] == str(destination)
    assert payload["planned"]["archived"] == str(archive_dir / "0123456789ab.torrent")
    assert not destination.exists()
    assert not archive_dir.exists()


def test_notion_row_create_help_mentions_todo_default(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["notion", "row-create", "--help"])

    assert exc_info.value.code == 0
    assert "Todo" in capsys.readouterr().out


def test_notion_row_create_dry_run_needs_no_token(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MC_NOTION_TOKEN", raising=False)
    monkeypatch.delenv("MC_NOTION_DATA_SOURCE_ID", raising=False)
    monkeypatch.setattr(cli, "_notion_client", lambda: pytest.fail("client requested"))

    assert (
        main(
            [
                "notion",
                "row-create",
                "--title",
                "Frieren",
                "--destination",
                "劇集",
                "--season",
                "1",
                "--year",
                "2023",
                "--tmdb-id",
                "4242",
                "--dry-run",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    properties = payload["planned"]["properties"]
    assert properties["Name"] == {"title": [{"text": {"content": "Frieren"}}]}
    assert properties["Destination"] == {"select": {"name": "劇集"}}
    assert properties["Status"] == {"select": {"name": "Todo"}}
    assert properties["Season"] == {"number": 1}
    assert properties["Release Year"] == {"number": 2023}
    assert properties["TMDB ID"] == {"number": 4242}


def test_notion_row_create_omits_absent_optional_properties(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        main(["notion", "row-create", "--title", "Film", "--destination", "電影", "--dry-run"]) == 0
    )
    properties = json.loads(capsys.readouterr().out)["planned"]["properties"]
    assert set(properties) == {"Name", "Destination", "Status"}
    assert properties["Status"] == {"select": {"name": "Todo"}}


def test_notion_row_create_real_run_calls_create_page(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    calls: dict[str, Any] = {}

    class FakeClient:
        def create_page(self, data_source_id: str, properties: dict[str, Any]) -> dict[str, Any]:
            calls.update({"data_source_id": data_source_id, "properties": properties})
            return {"id": "page-9", "url": "https://notion.so/page-9"}

    monkeypatch.setattr(cli, "_notion_client", lambda: FakeClient())

    assert (
        main(
            [
                "notion",
                "row-create",
                "--title",
                "Film",
                "--destination",
                "電影",
                "--year",
                "2026",
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "page_id": "page-9",
        "url": "https://notion.so/page-9",
        "errors": [],
    }
    assert calls["data_source_id"] == "data-source-1"
    assert calls["properties"]["Name"] == {"title": [{"text": {"content": "Film"}}]}
    assert calls["properties"]["Status"] == {"select": {"name": "Todo"}}
    assert calls["properties"]["Release Year"] == {"number": 2026}


def test_notion_row_create_real_run_requires_token(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")

    assert main(["notion", "row-create", "--title", "Film", "--destination", "電影"]) == 1
    assert "MC_NOTION_TOKEN" in json.loads(capsys.readouterr().out)["errors"][0]


def test_probe_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    info = {"runtime_seconds": 120.0, "width": 1920, "height": 1080}
    monkeypatch.setattr(cli, "probe", lambda _path: info)

    assert main(["probe", str(tmp_path / "ep.mkv")]) == 0
    assert json.loads(capsys.readouterr().out) == {**info, "errors": []}


def test_probe_error_emits_errors_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_path: Path) -> dict[str, object]:
        raise InspectError("ffprobe is not available on PATH")

    monkeypatch.setattr(cli, "probe", fail)

    assert main(["probe", str(tmp_path / "ep.mkv")]) == 1
    assert "ffprobe" in json.loads(capsys.readouterr().out)["errors"][0]


def test_frames_defaults_and_runtime_skip_probe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    movie = tmp_path / "movies" / "ep.mkv"
    captured: dict[str, Any] = {}

    def fake_frames(
        path: Path,
        positions: list[float],
        out_dir: Path,
        runtime_seconds: float | None = None,
    ) -> list[Path]:
        captured.update(
            {"path": path, "positions": positions, "out_dir": out_dir, "runtime": runtime_seconds}
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        return [out_dir / "frame_25.jpg", out_dir / "frame_50.jpg", out_dir / "frame_75.jpg"]

    monkeypatch.setattr(cli, "frames", fake_frames)
    monkeypatch.setattr(cli, "probe", lambda _path: pytest.fail("probe requested"))
    monkeypatch.setattr(cli.tempfile, "gettempdir", lambda: str(tmp_path))

    assert main(["frames", str(movie), "--runtime", "100"]) == 0

    expected = tmp_path / "media-curator-frames" / movie.stem
    payload = json.loads(capsys.readouterr().out)
    assert payload == {
        "frames": [
            str(expected / "frame_25.jpg"),
            str(expected / "frame_50.jpg"),
            str(expected / "frame_75.jpg"),
        ],
        "errors": [],
    }
    assert captured["path"] == movie
    assert captured["positions"] == [0.25, 0.5, 0.75]
    assert captured["out_dir"] == expected
    assert captured["runtime"] == 100


def test_frames_without_runtime_calls_probe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    movie = tmp_path / "ep.mkv"
    out_dir = tmp_path / "shots"
    calls: dict[str, Any] = {"probes": 0}

    def fake_probe(path: Path) -> dict[str, object]:
        calls["probes"] += 1
        calls["probe_path"] = path
        return {"runtime_seconds": 200.0}

    def fake_frames(
        path: Path,
        positions: list[float],
        out: Path,
        runtime_seconds: float | None = None,
    ) -> list[Path]:
        calls.update({"positions": positions, "out_dir": out, "runtime": runtime_seconds})
        return [out / "frame_50.jpg"]

    monkeypatch.setattr(cli, "probe", fake_probe)
    monkeypatch.setattr(cli, "frames", fake_frames)

    assert main(["frames", str(movie), "--at", "50", "--out", str(out_dir)]) == 0

    assert json.loads(capsys.readouterr().out) == {
        "frames": [str(out_dir / "frame_50.jpg")],
        "errors": [],
    }
    assert calls["probes"] == 1
    assert calls["probe_path"] == movie
    assert calls["positions"] == [0.5]
    assert calls["out_dir"] == out_dir
    assert calls["runtime"] == 200.0


def test_frames_probe_failure_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_path: Path) -> dict[str, object]:
        raise InspectError("ffprobe failed")

    monkeypatch.setattr(cli, "probe", fail)
    monkeypatch.setattr(cli, "frames", lambda *_a, **_kw: pytest.fail("frames requested"))

    assert main(["frames", str(tmp_path / "ep.mkv")]) == 1
    assert "ffprobe failed" in json.loads(capsys.readouterr().out)["errors"][0]


@pytest.mark.parametrize("value", ["0", "101", "-5", "25,200", "abc"])
def test_frames_rejects_invalid_positions(
    value: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["frames", str(tmp_path / "ep.mkv"), "--at", value])

    assert exc_info.value.code == 2
    assert "--at" in capsys.readouterr().err


def _finalize_argv(job: Path, candidate: Path, destination: Path, *extra: str) -> list[str]:
    return [
        "task",
        "deploy",
        "finalize",
        "--job",
        str(job),
        "--candidate-root",
        str(candidate),
        "--destination-root",
        str(destination),
        *extra,
    ]


def _promoted_roots(tmp_path: Path) -> tuple[Path, Path]:
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    destination.mkdir()
    backup = destination.with_name("destination.backup-20261221-000000")
    backup.mkdir()
    return candidate, destination


def test_finalize_promoted_passes_gate_and_sets_done(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate, destination = _promoted_roots(tmp_path)
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")

    assert main(_finalize_argv(job_path, candidate, destination)) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "promoted"
    assert payload["gate_passed"] is True
    assert payload["stage"] == "done"
    state = _state(job_path)
    assert state["stage"] == "done"
    entry = state["history"][-1]
    assert entry["task"] == "deploy_finalize"
    assert entry["outcome"] == "ok"
    assert state["last_host"]


def test_finalize_promoted_pure_add_passes_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate = tmp_path / "candidate"
    destination = tmp_path / "Show" / "Season 02"
    destination.mkdir(parents=True)
    job_path = _job_file(
        tmp_path,
        stage="verify",
        verify_status="passed",
        history=[
            {
                "task": "deploy_replace_pure_add",
                "detail": f"promoted into {destination}",
                "outcome": "ok",
                "ts": "2026-12-21T00:00:00+00:00",
            }
        ],
    )

    assert main(_finalize_argv(job_path, candidate, destination)) == 0
    capsys.readouterr()
    assert _state(job_path)["stage"] == "done"


def test_finalize_field_pure_add_with_posix_history_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Regression: candidate moved, target present, no backup, history path uses /."""
    candidate = tmp_path / "candidate"
    destination = tmp_path / "Show" / "Season 02"
    destination.mkdir(parents=True)
    job_path = _job_file(
        tmp_path,
        stage="verify",
        verify_status="passed",
        history=[
            {
                "task": "deploy_replace_pure_add",
                "detail": f"promoted into {destination.as_posix()}",
                "outcome": "ok",
                "ts": "2026-12-21T00:00:00+00:00",
            }
        ],
    )

    assert main(_finalize_argv(job_path, candidate, destination)) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "promoted_pure_add"
    assert payload["gate_passed"] is True
    assert _state(job_path)["stage"] == "done"


def test_finalize_verify_status_none_fails_without_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate, destination = _promoted_roots(tmp_path)
    job_path = _job_file(tmp_path, stage="verify", verify_status=None)
    before = job_path.read_text(encoding="utf-8")

    assert main(_finalize_argv(job_path, candidate, destination)) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["gate_passed"] is False
    assert job_path.read_text(encoding="utf-8") == before


def test_finalize_stage_below_verify_fails_without_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate, destination = _promoted_roots(tmp_path)
    job_path = _job_file(tmp_path, stage="organize", verify_status="passed")
    before = job_path.read_text(encoding="utf-8")

    assert main(_finalize_argv(job_path, candidate, destination)) == 1
    capsys.readouterr()
    assert job_path.read_text(encoding="utf-8") == before


def test_finalize_ambiguous_state_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    destination.mkdir()
    job_path = _job_file(tmp_path, stage="verify", verify_status=None)
    before = job_path.read_text(encoding="utf-8")

    assert main(_finalize_argv(job_path, candidate, destination)) == 1

    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "ambiguous"
    assert payload["gate_passed"] is False
    assert job_path.read_text(encoding="utf-8") == before


def test_finalize_unrecorded_promoted_advances_and_records_deploy_new(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    destination.mkdir()
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")

    assert main(_finalize_argv(job_path, candidate, destination)) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "promoted_unrecorded"
    assert payload["gate_passed"] is True
    assert payload["stage"] == "done"
    state = _state(job_path)
    assert state["stage"] == "done"
    assert state["destination_root"] == str(destination)
    tasks = [entry["task"] for entry in state["history"]]
    assert "deploy_new" in tasks
    assert "deploy_finalize" in tasks


def test_finalize_intact_state_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate = tmp_path / "candidate"
    destination = tmp_path / "destination"
    candidate.mkdir()
    destination.mkdir()
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")

    assert main(_finalize_argv(job_path, candidate, destination)) == 1
    assert json.loads(capsys.readouterr().out)["state"] == "intact"


def test_finalize_dry_run_reports_plan_without_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate, destination = _promoted_roots(tmp_path)
    job_path = _job_file(tmp_path, stage="verify", verify_status="passed")
    before = job_path.read_text(encoding="utf-8")

    assert main(_finalize_argv(job_path, candidate, destination, "--dry-run")) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "promoted"
    assert payload["dry_run"] is True
    assert payload["planned"] == {"stage": "done"}
    assert job_path.read_text(encoding="utf-8") == before


def test_job_suffix_composes_default_job_id_and_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = [
        "task",
        "bind",
        "--notion-page",
        "page-1",
        "--qbit-hash",
        "0123456789abcdef",
        "--runtime-root",
        str(tmp_path),
        "--staging-root",
        str(tmp_path / "staging"),
        "--library-root",
        str(tmp_path / "library"),
        "--job-suffix",
        "s01",
    ]

    (tmp_path / "library").mkdir(parents=True, exist_ok=True)
    assert main(argv) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["job_id"] == "0123456789ab-s01"
    expected_path = tmp_path / ".media-curator" / "jobs" / "0123456789ab-s01.json"
    assert Path(payload["job_path"]) == expected_path
    assert expected_path.exists()


def test_job_suffix_absent_keeps_hash_prefix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_bind_argv(tmp_path)) == 0
    assert json.loads(capsys.readouterr().out)["job_id"] == "abc123"


def _bind_argv_no_staging(tmp_path: Path, *extra: str) -> list[str]:
    (tmp_path / "library").mkdir(parents=True, exist_ok=True)
    return [
        "task",
        "bind",
        "--notion-page",
        "page-1",
        "--qbit-hash",
        "0123456789abcdef",
        "--runtime-root",
        str(tmp_path),
        "--library-root",
        str(tmp_path / "library"),
        *extra,
    ]


def test_bind_derives_staging_root_when_omitted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_bind_argv_no_staging(tmp_path)) == 0

    payload = json.loads(capsys.readouterr().out)
    expected = tmp_path / ".media-curator" / "staging" / "0123456789ab"
    assert Path(payload["staging_root"]) == expected.resolve()
    state = _state(Path(payload["job_path"]))
    assert Path(state["staging_root"]) == expected.resolve()


def test_bind_staging_suffix_flows_into_derived_root(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_bind_argv_no_staging(tmp_path, "--job-suffix", "s01")) == 0

    payload = json.loads(capsys.readouterr().out)
    expected = tmp_path / ".media-curator" / "staging" / "0123456789ab-s01"
    assert Path(payload["staging_root"]) == expected.resolve()


def test_bind_explicit_staging_root_wins(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(_bind_argv(tmp_path, "--job-suffix", "s01")) == 0

    payload = json.loads(capsys.readouterr().out)
    assert Path(payload["staging_root"]) == (tmp_path / "staging").resolve()


def test_bind_empty_explicit_staging_root_still_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _bind_argv_no_staging(tmp_path, "--staging-root", "")

    assert main(argv) == 1

    assert "staging_root" in json.loads(capsys.readouterr().out)["errors"][0]


@pytest.mark.parametrize(
    "slug",
    ["S01", "s_01", "-s01", "s01-", "a--b", "abcdefgh-abcdefgh", "toolongslug12345", "s01 x"],
)
def test_job_suffix_rejects_invalid_slugs(
    slug: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(_bind_argv(tmp_path, "--job-suffix", slug))

    assert exc_info.value.code == 2
    assert "--job-suffix" in capsys.readouterr().err


def test_stage_records_history_and_last_host(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "download"
    source.mkdir()
    (source / "episode.mkv").write_bytes(b"video")
    staging = tmp_path / "staging"
    job_path = _job_file(tmp_path, staging_root=str(staging))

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

    state = _state(job_path)
    assert state["stage"] == "stage"
    entry = state["history"][-1]
    assert entry["task"] == "stage"
    assert str(source) in entry["detail"]
    assert entry["outcome"] == "ok"
    assert state["last_host"]
    assert state["last_op_ts"].endswith("+00:00")


def test_deploy_new_records_history(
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
    state = _state(job_path)
    assert state["history"][-1]["task"] == "deploy_new"
    assert str(tmp_path / "dest") in state["history"][-1]["detail"]


def test_verify_series_records_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path, stage="organize")
    monkeypatch.setattr(
        cli,
        "verify_mapped_library",
        lambda *_a, **_kw: VerificationResult(checked=[], errors=[]),
    )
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
                "verify",
                "series",
                str(tmp_path),
                "--mapping",
                str(mapping),
                "--job",
                str(job_path),
            ]
        )
        == 0
    )
    capsys.readouterr()
    state = _state(job_path)
    assert state["history"][-1]["task"] == "verify"
    assert state["last_host"]


def test_organize_series_payload_passes_through_already_placed_and_subtitle_states(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    source = tmp_path / "staging" / "Show - 01.mkv"
    destination = tmp_path / "library" / "Show" / "Season 01" / "Show - 01.mkv"
    result = MappedOrganizeResult(
        files_placed=[],
        subtitles=MappedSubtitleResult(placed=[], errors=[]),
        nfos=MappedNFOResult(created=[], updated=[], skipped=[], errors=[]),
        errors=[],
        already_placed=[(source, destination)],
        subtitle_states=[(destination, "absent")],
    )
    monkeypatch.setattr(cli, "organize_mapped_series", lambda *_a, **_kw: result)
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
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(mapping),
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["already_placed"] == [{"source": str(source), "destination": str(destination)}]
    assert payload["subtitle_states"] == [{"path": str(destination), "state": "absent"}]
    assert payload["subtitle_locale_notes"] == []
    assert _state(job_path)["history"][-1]["task"] == "organize"


def test_organize_movie_payload_passes_through_subtitle_states(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    destination = tmp_path / "library" / "Movie (2026)" / "Movie.mkv"
    result = MovieOrganizeResult(
        files_placed=[],
        extras=[],
        errors=[],
        subtitle_states=[(destination, "absent")],
    )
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
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["subtitle_states"] == [{"path": str(destination), "state": "absent"}]
    assert payload["subtitle_collisions"] == []
    assert payload["extra_videos"] == []


def test_organize_movie_payload_passes_through_collisions_and_extra_videos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    destination = tmp_path / "library" / "Movie (2026)" / "Movie.mkv"
    subtitle = tmp_path / "staging" / "Movie.cht.srt"
    result = MovieOrganizeResult(
        files_placed=[],
        extras=[],
        errors=[],
        subtitle_collisions=[
            {"video": destination, "sources": [subtitle], "normalized": "Movie.zh-hant.srt"}
        ],
        subtitle_locale_notes=[{"video": destination, "note": "ambiguous_multi_language"}],
        extra_videos=["trailer.mp4"],
    )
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
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["extra_videos"] == ["trailer.mp4"]
    assert payload["subtitle_collisions"] == [
        {
            "video": str(destination),
            "sources": [str(subtitle)],
            "normalized": "Movie.zh-hant.srt",
        }
    ]
    assert payload["subtitle_locale_notes"] == [
        {"video": str(destination), "note": "ambiguous_multi_language"}
    ]


def test_organize_series_payload_passes_through_subtitle_collisions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    job_path = _job_file(tmp_path)
    destination = tmp_path / "library" / "Show" / "Season 01" / "Show - 01.mkv"
    subtitle = tmp_path / "staging" / "Show - 01.cht.srt"
    result = MappedOrganizeResult(
        files_placed=[],
        subtitles=MappedSubtitleResult(placed=[], errors=[]),
        nfos=MappedNFOResult(created=[], updated=[], skipped=[], errors=[]),
        errors=[],
        subtitle_collisions=[
            {"video": destination, "sources": [subtitle], "normalized": "Show - 01.zh-hant.srt"}
        ],
    )
    monkeypatch.setattr(cli, "organize_mapped_series", lambda *_a, **_kw: result)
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
                "organize",
                "series",
                "s",
                "o",
                "--mapping",
                str(mapping),
                "--job",
                str(job_path),
            ]
        )
        == 0
    )

    payload = json.loads(capsys.readouterr().out)
    assert payload["subtitle_collisions"] == [
        {
            "video": str(destination),
            "sources": [str(subtitle)],
            "normalized": "Show - 01.zh-hant.srt",
        }
    ]


def _split_plan_file(tmp_path: Path, plan: Any) -> Path:
    path = tmp_path / "split-plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def test_split_happy_path_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "a.mkv").write_bytes(b"video")
    plan = _split_plan_file(tmp_path, {"items": [{"name": "Movie A", "files": ["a.mkv"]}]})

    assert main(["task", "split", str(staging), "--plan", str(plan)]) == 0

    payload = json.loads(capsys.readouterr().out)
    expected_dest = staging / "_items" / "Movie A" / "a.mkv"
    assert payload["errors"] == []
    assert payload["planned"] == 1
    assert payload["items"] == [
        {
            "name": "Movie A",
            "destination": str(staging / "_items" / "Movie A"),
            "files_moved": [str(expected_dest)],
            "files_skipped": [],
        }
    ]
    assert expected_dest.is_file()
    assert not (staging / "a.mkv").exists()


def test_split_dry_run_reports_without_moving(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "a.mkv").write_bytes(b"video")
    plan = _split_plan_file(tmp_path, {"items": [{"name": "Movie A", "files": ["a.mkv"]}]})

    assert main(["task", "split", str(staging), "--plan", str(plan), "--dry-run"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["items"][0]["files_moved"] == [str(staging / "_items" / "Movie A" / "a.mkv")]
    assert (staging / "a.mkv").is_file()
    assert not (staging / "_items").exists()


def test_split_plan_error_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    plan = _split_plan_file(tmp_path, {"items": []})

    assert main(["task", "split", str(staging), "--plan", str(plan)]) == 1
    assert json.loads(capsys.readouterr().out)["errors"]


def test_split_missing_plan_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()

    assert main(["task", "split", str(staging), "--plan", str(tmp_path / "absent.json")]) == 1
    assert json.loads(capsys.readouterr().out)["errors"]


def test_split_result_errors_exit_one_with_payload(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    plan = _split_plan_file(tmp_path, {"items": [{"name": "Movie A", "files": ["missing.mkv"]}]})

    assert main(["task", "split", str(staging), "--plan", str(plan)]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["planned"] == 1
    assert payload["items"] == []
    assert payload["errors"]
