"""CLI JSON output contract snapshots.

Each snapshot under ``tests/contract/<name>.json`` freezes the exact JSON payload
shape the agent-facing CLI emits; keys are the contract and volatile values are
normalized before comparison.

Normalization rules (``_normalize``):

* ISO-8601 timestamps and backup-name timestamps (``YYYYMMDD-HHMMSS``) become
  ``<TS>``.
* Strings containing the test ``tmp_path`` root have that root replaced with
  ``<PATH>``; path separators inside those strings become ``/``. This covers
  both standalone path values and paths embedded in messages.
* Any remaining absolute path (drive letter, leading ``/`` or UNC) becomes
  ``<PATH>``.
* Dict keys, list shapes and all non-volatile values are preserved.

Regenerate snapshots after an intentional CLI contract change:

    PowerShell: $env:MC_RECORD_CONTRACTS = "1"; uv run pytest tests/unit/test_cli_contract.py -q
    bash:       MC_RECORD_CONTRACTS=1 uv run pytest tests/unit/test_cli_contract.py -q

Without the env var the tests compare normalized payloads against the recorded
JSON and fail with a unified diff on drift.
"""

from __future__ import annotations

import difflib
import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import media_curator.cli as cli
from media_curator.cli import main
from media_curator.features.inspect import InspectError
from media_curator.services.qbittorrent import TorrentStatus

CONTRACT_DIR = Path(__file__).resolve().parents[1] / "contract"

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

_ISO_TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$")
_BACKUP_TS = re.compile(r"\d{8}-\d{6}")
_ABS_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|/|\\\\)")

Builder = Callable[
    [Path, pytest.MonkeyPatch, pytest.CaptureFixture[str]],
    tuple[int, dict[str, Any]],
]


@pytest.fixture(autouse=True)
def _isolated_media_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disable dotenv loading so tests never read the developer's real .env."""
    for name in _MC_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli, "_dotenv_paths", lambda: [])


def _normalize(payload: Any, tmp_root: Path) -> Any:
    roots = sorted(
        {
            str(tmp_root),
            str(tmp_root.resolve()),
            tmp_root.as_posix(),
            tmp_root.resolve().as_posix(),
        },
        key=len,
        reverse=True,
    )
    root_pattern = re.compile("|".join(re.escape(root) for root in roots if root), re.IGNORECASE)

    def walk(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, str):
            if _ISO_TS.fullmatch(value):
                return "<TS>"
            if root_pattern.search(value):
                text = root_pattern.sub("<PATH>", value).replace("\\", "/")
                return _BACKUP_TS.sub("<TS>", text)
            if _ABS_PATH.match(value):
                return "<PATH>"
        return value

    return walk(payload)


def _record_contract(name: str, payload: dict[str, Any]) -> Path:
    """Write one normalized payload snapshot to ``tests/contract``."""
    path = CONTRACT_DIR / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, dict[str, Any]]:
    code = main(argv)
    parsed: Any = json.loads(capsys.readouterr().out)
    assert isinstance(parsed, dict), f"payload is not a JSON object: {type(parsed)!r}"
    return code, parsed


def _job_file(tmp_path: Path, *, stage: str = "download", **fields: Any) -> Path:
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


def _write_job(path: Path, **fields: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fields), encoding="utf-8")


def _write_mapping(tmp_path: Path, data: dict[str, Any]) -> Path:
    path = tmp_path / "episode-map.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _page(page_id: str, *, status: str, title: str = "Show") -> dict[str, Any]:
    return {
        "id": page_id,
        "properties": {
            "名稱": {"title": [{"plain_text": title}]},
            "Destination": {"select": {"name": "劇集"}},
            "季度": {"number": 1},
            "發佈年份": {"number": 2026},
            "狀態": {"select": {"name": status}},
            "Context": {"rich_text": [{"plain_text": "context"}]},
            "TMDB ID": {"number": 123},
            "備注": {"rich_text": [{"plain_text": "note"}]},
        },
    }


class FakeNotionClient:
    def __init__(self, *responses: dict[str, Any]) -> None:
        self._responses = list(responses) or [
            {"results": [], "has_more": False, "next_cursor": None}
        ]
        self._calls = 0

    def query_data_source(self, data_source_id: str, **kwargs: Any) -> dict[str, Any]:
        del data_source_id, kwargs
        response = self._responses[min(self._calls, len(self._responses) - 1)]
        self._calls += 1
        return response


class FakeQBitClient:
    def __init__(self, torrents: list[TorrentStatus]) -> None:
        self._torrents = torrents

    def torrents(self, hashes: list[str] | None = None) -> list[TorrentStatus]:
        del hashes
        return list(self._torrents)


def _mapping_series(tmp_path: Path, *, original_language: str | None = "zh") -> Path:
    episodes = [
        {"file": "Show - 01.mkv", "season": 1, "episode": 1, "title": "One"},
        {"file": "Show - 02.mkv", "season": 1, "episode": 2, "title": "Two"},
    ]
    series: dict[str, Any] = {"title": "Show", "year": 2026, "tmdb_id": 123}
    if original_language is not None:
        series["original_language"] = original_language
    return _write_mapping(tmp_path, {"series": series, "episodes": episodes})


def _build_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    runtime_root = tmp_path / "jobs"
    _write_job(
        runtime_root / ".media-curator" / "jobs" / "job-1.json",
        job_id="job-1",
        stage="organize",
        runtime_root=str(tmp_path / "job"),
        staging_root=str(tmp_path / "staging"),
        library_root=str(tmp_path / "library"),
        notion_page_id="page-1",
        qbit_hash="abc123",
    )
    pages = [
        _page("page-1", status="Downloading", title="Show"),
        _page("page-2", status="Done", title="Other"),
    ]
    torrents = [
        TorrentStatus(
            hash="abc123",
            name="Release",
            state="uploading",
            progress=1.0,
            completion_on=1766361600,
            content_path=str(tmp_path / "downloads" / "Release"),
            size=2048,
        ),
        TorrentStatus(
            hash="def456",
            name="Spare",
            state="downloading",
            progress=0.5,
            completion_on=0,
            content_path=str(tmp_path / "downloads" / "Spare"),
            size=1024,
        ),
    ]
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    monkeypatch.setattr(
        cli,
        "_notion_client",
        lambda: FakeNotionClient({"results": pages, "has_more": False, "next_cursor": None}),
    )
    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeQBitClient(torrents))
    return _run(["status", "--runtime-root", str(runtime_root)], capsys)


def _build_inventory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    root = tmp_path / "media"
    (root / "subs").mkdir(parents=True)
    (root / "Show - 01.mkv").write_bytes(b"video-data")
    (root / "Show - 01.nfo").write_bytes(b"<episodedetails/>")
    (root / "Show - 01.zh-hant.srt").write_bytes(b"subtitle")
    (root / "poster.jpg").write_bytes(b"image")
    (root / "unknown.bin").write_bytes(b"binary")
    (root / "subs" / "extra.ass").write_bytes(b"ass")
    return _run(["inventory", str(root)], capsys)


def _build_qbittorrent_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    torrents = [
        TorrentStatus(
            hash="abc123",
            name="Release",
            state="uploading",
            progress=1.0,
            completion_on=1766361600,
            content_path=str(tmp_path / "downloads" / "Release"),
            size=2048,
        ),
        TorrentStatus(
            hash="def456",
            name="Spare",
            state="downloading",
            progress=0.5,
            completion_on=0,
            content_path=str(tmp_path / "downloads" / "Spare"),
            size=1024,
        ),
    ]
    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeQBitClient(torrents))
    return _run(["qbittorrent", "list"], capsys)


def _build_notion_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del tmp_path
    pages = [_page("page-1", status="Downloading")]
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    monkeypatch.setattr(
        cli,
        "_notion_client",
        lambda: FakeNotionClient({"results": pages, "has_more": False, "next_cursor": None}),
    )
    return _run(["notion", "list", "--limit", "5"], capsys)


def _build_task_sync_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    runtime_root = tmp_path / "jobs"
    _write_job(
        runtime_root / ".media-curator" / "jobs" / "job-1.json",
        job_id="job-1",
        stage="organize",
        runtime_root=str(tmp_path / "job"),
        staging_root=str(tmp_path / "staging"),
        library_root=str(tmp_path / "library"),
        notion_page_id="page-1",
        qbit_hash="abc123",
    )
    _write_job(
        runtime_root / ".media-curator" / "jobs" / "job-2.json",
        job_id="job-2",
        stage="done",
        verify_status="passed",
        runtime_root=str(tmp_path / "job"),
        staging_root=str(tmp_path / "staging"),
        library_root=str(tmp_path / "library"),
        notion_page_id="page-2",
        qbit_hash="def456",
    )
    pages = [
        _page("page-1", status="Downloading", title="Show"),
        _page("page-2", status="Done", title="Other"),
    ]
    torrents = [
        TorrentStatus(
            hash="abc123",
            name="Release",
            state="uploading",
            progress=1.0,
            completion_on=1766361600,
            content_path=str(tmp_path / "downloads" / "Release"),
            size=2048,
        ),
        TorrentStatus(
            hash="def456",
            name="Other",
            state="uploading",
            progress=1.0,
            completion_on=1766361600,
            content_path=str(tmp_path / "downloads" / "Other"),
            size=1024,
        ),
    ]
    monkeypatch.setenv("MC_NOTION_TOKEN", "token")
    monkeypatch.setenv("MC_NOTION_DATA_SOURCE_ID", "data-source-1")
    monkeypatch.setenv("MC_QBIT_URL", "http://localhost:8080")
    monkeypatch.setattr(
        cli,
        "_notion_client",
        lambda: FakeNotionClient({"results": pages, "has_more": False, "next_cursor": None}),
    )
    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeQBitClient(torrents))
    return _run(["task", "sync", "--runtime-root", str(runtime_root), "--dry-run"], capsys)


def _build_init(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    runtime_root = tmp_path / "media"
    runtime_root.mkdir()
    for name in ("alpha", "beta", ".hidden"):
        (runtime_root / name).mkdir()
    (runtime_root / "readme.txt").write_text("ignored", encoding="utf-8")
    movies = tmp_path / "movies"
    movies.mkdir()
    series = tmp_path / "series"
    series.mkdir()
    monkeypatch.setattr(
        "media_curator.init.home_env_path",
        lambda: tmp_path / "home" / "media-curator" / ".env",
    )
    for name, value in (
        ("MC_NOTION_TOKEN", "token"),
        ("MC_NOTION_DATA_SOURCE_ID", "data-source-1"),
        ("MC_QBIT_URL", "http://localhost:8080"),
    ):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(
        cli,
        "_notion_client",
        lambda: FakeNotionClient({"results": [], "has_more": False, "next_cursor": None}),
    )
    monkeypatch.setattr(cli, "_qbit_client", lambda: FakeQBitClient([]))
    monkeypatch.setattr("media_curator.init.probe_available", lambda: True)
    return _run(
        [
            "init",
            "--runtime-root",
            str(runtime_root),
            "--library-root",
            f"電影={movies}",
            "--library-root",
            f"劇集={series}",
            "--live",
        ],
        capsys,
    )


def _build_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    root = tmp_path / "media"
    root.mkdir()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setattr("media_curator.init.home_env_path", lambda: tmp_path / "home" / ".env")
    monkeypatch.setenv("MC_RUNTIME_ROOT", str(root))
    monkeypatch.setattr("media_curator.preflight.shutil.which", lambda _name: None)
    return _run(["preflight"], capsys)


def _build_task_bind_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    (tmp_path / "library").mkdir()
    (tmp_path / "downloads" / "Release").mkdir(parents=True)
    return _run(
        [
            "task",
            "bind",
            "--notion-page",
            "page-1",
            "--qbit-hash",
            "abc123",
            "--runtime-root",
            str(tmp_path / "jobroot"),
            "--staging-root",
            str(tmp_path / "staging"),
            "--library-root",
            str(tmp_path / "library"),
            "--qbit-name",
            "Release",
            "--source-path",
            str(tmp_path / "downloads" / "Release"),
            "--tmdb-id",
            "123",
            "--job-suffix",
            "s01",
            "--job",
            str(tmp_path / "job.json"),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_stage_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    source = tmp_path / "download"
    source.mkdir()
    (source / "episode.mkv").write_bytes(b"video")
    job = _job_file(tmp_path, staging_root=str(tmp_path / "staging"))
    return _run(
        [
            "task",
            "stage",
            "--source-path",
            str(source),
            "--staging-root",
            str(tmp_path / "staging"),
            "--job",
            str(job),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_organize_series_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "Show - 01.mkv").write_bytes(b"video1")
    (staging / "Show - 01.cht.srt").write_bytes(b"subtitle")
    (staging / "Show - 01.zh-hant.srt").write_bytes(b"subtitle2")
    (staging / "Show - 02.zh-hant.srt").write_bytes(b"subtitle3")
    (staging / "poster.jpg").write_bytes(b"art")
    library = tmp_path / "library"
    existing = library / "Show (2026) [tmdbid-123]" / "Season 01"
    existing.mkdir(parents=True)
    (existing / "Show - 02.mkv").write_bytes(b"video2")
    mapping = _mapping_series(tmp_path)
    job = _job_file(tmp_path)
    return _run(
        [
            "task",
            "organize",
            "series",
            str(staging),
            str(library),
            "--mapping",
            str(mapping),
            "--job",
            str(job),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_organize_movie_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "Movie.mkv").write_bytes(b"m" * 1000)
    (staging / "trailer.mkv").write_bytes(b"t" * 100)
    (staging / "Movie.en.zh.srt").write_bytes(b"subtitle")
    (staging / "Movie.eng.zh.srt").write_bytes(b"subtitle2")
    (staging / "poster.jpg").write_bytes(b"art")
    library = tmp_path / "library"
    job = _job_file(tmp_path)
    return _run(
        [
            "task",
            "organize",
            "movie",
            str(staging),
            str(library),
            "--folder-name",
            "Movie (2026)",
            "--main-video",
            "Movie.mkv",
            "--job",
            str(job),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_subtitles_series_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "Show - 01.mkv").write_bytes(b"video")
    (staging / "Show - 01.cht.srt").write_bytes(b"subtitle")
    (staging / "Show - 01.zh-hant.srt").write_bytes(b"subtitle2")
    mapping = _mapping_series(tmp_path)
    job = _job_file(tmp_path)
    return _run(
        [
            "task",
            "subtitles",
            "series",
            str(staging),
            str(tmp_path / "candidate"),
            "--mapping",
            str(mapping),
            "--job",
            str(job),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_subtitles_movie_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "Movie.en.zh.srt").write_bytes(b"subtitle")
    (staging / "Movie.eng.zh.srt").write_bytes(b"subtitle2")
    library = tmp_path / "library"
    movie = library / "Movie (2026)"
    movie.mkdir(parents=True)
    (movie / "Movie.mkv").write_bytes(b"video")
    job = _job_file(tmp_path)
    return _run(
        [
            "task",
            "subtitles",
            "movie",
            str(staging),
            str(library),
            "--folder-name",
            "Movie (2026)",
            "--job",
            str(job),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_verify_series(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    candidate = tmp_path / "candidate"
    season = candidate / "Season 01"
    season.mkdir(parents=True)
    (season / "Show - 01.mkv").write_bytes(b"video")
    (season / "Show - 01.nfo").write_text(
        "<episodedetails><title>One</title><season>1</season><episode>1</episode></episodedetails>",
        encoding="utf-8",
    )
    mapping = _write_mapping(
        tmp_path,
        {
            "series": {"title": "Show", "year": 2026, "tmdb_id": 123},
            "episodes": [{"file": "Show - 01.mkv", "season": 1, "episode": 1, "title": "One"}],
        },
    )
    job = _job_file(tmp_path, stage="organize")
    return _run(
        [
            "task",
            "verify",
            "series",
            str(candidate),
            "--mapping",
            str(mapping),
            "--job",
            str(job),
        ],
        capsys,
    )


def _build_task_deploy_new_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    candidate = tmp_path / "candidate"
    candidate.mkdir()
    (candidate / "Show - 01.mkv").write_bytes(b"video")
    destination = tmp_path / "library" / "Show (2026) [tmdbid-123]"
    job = _job_file(tmp_path, stage="verify", verify_status="passed")
    return _run(
        [
            "task",
            "deploy",
            "new",
            "--candidate-root",
            str(candidate),
            "--destination-root",
            str(destination),
            "--job",
            str(job),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_deploy_replace_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    show = tmp_path / "library" / "Show"
    target_season = show / "Season 02"
    target_season.mkdir(parents=True)
    (target_season / "Show - 02.mkv").write_bytes(b"old")
    (target_season / "poster.jpg").write_bytes(b"art")
    (target_season / "extra.txt").write_bytes(b"extra")
    candidate = tmp_path / "candidate"
    (candidate / "Season 02").mkdir(parents=True)
    (candidate / "Season 02" / "Show - 02.mkv").write_bytes(b"new")
    (candidate / "Season 01").mkdir(parents=True)
    (candidate / "Season 01" / "Show - 01.mkv").write_bytes(b"keep")
    job = _job_file(tmp_path, stage="verify", verify_status="passed")
    return _run(
        [
            "task",
            "deploy",
            "replace",
            "--candidate-root",
            str(candidate),
            "--target-root",
            str(show),
            "--scope",
            "season",
            "--season",
            "2",
            "--delete",
            "--job",
            str(job),
            "--dry-run",
        ],
        capsys,
    )


def _build_task_split_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "a.mkv").write_bytes(b"video")
    (staging / "a.en.srt").write_bytes(b"subtitle")
    plan = tmp_path / "split-plan.json"
    plan.write_text(
        json.dumps({"items": [{"name": "Movie A", "files": ["a.mkv", "a.en.srt"]}]}),
        encoding="utf-8",
    )
    return _run(
        ["task", "split", str(staging), "--plan", str(plan), "--dry-run"],
        capsys,
    )


def _build_task_subtitles_resolve_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    del monkeypatch
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "Show - 01.cht.srt").write_bytes(b"subtitle")
    plan = tmp_path / "rename-plan.json"
    plan.write_text(
        json.dumps({"renames": [{"file": "Show - 01.cht.srt", "to": "Show - 01.zh-hant.srt"}]}),
        encoding="utf-8",
    )
    return _run(
        ["task", "subtitles", "resolve", str(staging), "--plan", str(plan), "--dry-run"],
        capsys,
    )


def _build_probe_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    def fail(_path: Path) -> dict[str, object]:
        raise InspectError("ffprobe failed for contract fixture")

    monkeypatch.setattr(cli, "probe", fail)
    return _run(["probe", str(tmp_path / "episode.mkv")], capsys)


def _build_frames_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict[str, Any]]:
    def fail(_path: Path) -> dict[str, object]:
        raise InspectError("ffprobe failed for frames contract fixture")

    monkeypatch.setattr(cli, "probe", fail)
    monkeypatch.setattr(cli, "frames", lambda *_a, **_kw: pytest.fail("frames requested"))
    return _run(["frames", str(tmp_path / "episode.mkv")], capsys)


BUILDERS: dict[str, Builder] = {
    "status": _build_status,
    "init": _build_init,
    "preflight": _build_preflight,
    "inventory": _build_inventory,
    "qbittorrent_list": _build_qbittorrent_list,
    "notion_list": _build_notion_list,
    "task_sync_dry_run": _build_task_sync_dry_run,
    "task_bind_dry_run": _build_task_bind_dry_run,
    "task_stage_dry_run": _build_task_stage_dry_run,
    "task_organize_series_dry_run": _build_task_organize_series_dry_run,
    "task_organize_movie_dry_run": _build_task_organize_movie_dry_run,
    "task_subtitles_series_dry_run": _build_task_subtitles_series_dry_run,
    "task_subtitles_movie_dry_run": _build_task_subtitles_movie_dry_run,
    "task_verify_series": _build_task_verify_series,
    "task_deploy_new_dry_run": _build_task_deploy_new_dry_run,
    "task_deploy_replace_dry_run": _build_task_deploy_replace_dry_run,
    "task_split_dry_run": _build_task_split_dry_run,
    "task_subtitles_resolve_dry_run": _build_task_subtitles_resolve_dry_run,
    "probe_error": _build_probe_error,
    "frames_error": _build_frames_error,
}

EXPECTED_EXIT: dict[str, int] = {
    "status": 0,
    "init": 0,
    "preflight": 1,
    "inventory": 0,
    "qbittorrent_list": 0,
    "notion_list": 0,
    "task_sync_dry_run": 0,
    "task_bind_dry_run": 0,
    "task_stage_dry_run": 0,
    "task_organize_series_dry_run": 0,
    "task_organize_movie_dry_run": 0,
    "task_subtitles_series_dry_run": 0,
    "task_subtitles_movie_dry_run": 0,
    "task_verify_series": 0,
    "task_deploy_new_dry_run": 0,
    "task_deploy_replace_dry_run": 0,
    "task_split_dry_run": 0,
    "task_subtitles_resolve_dry_run": 0,
    "probe_error": 1,
    "frames_error": 1,
}


def _diff(name: str, expected: dict[str, Any], actual: dict[str, Any]) -> str:
    expected_lines = json.dumps(expected, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
    actual_lines = json.dumps(actual, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
    return "\n".join(
        difflib.unified_diff(
            expected_lines,
            actual_lines,
            fromfile=f"{name}.json (recorded)",
            tofile=f"{name}.json (actual)",
            lineterm="",
        )
    )


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_cli_payload_contract(
    name: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code, payload = BUILDERS[name](tmp_path, monkeypatch, capsys)
    assert exit_code == EXPECTED_EXIT[name]
    normalized = _normalize(payload, tmp_path)
    if os.environ.get("MC_RECORD_CONTRACTS") == "1":
        _record_contract(name, normalized)
        return
    snapshot_path = CONTRACT_DIR / f"{name}.json"
    assert snapshot_path.is_file(), (
        f"Missing contract snapshot {snapshot_path}; record with MC_RECORD_CONTRACTS=1"
    )
    expected = json.loads(snapshot_path.read_text(encoding="utf-8"))
    if normalized != expected:
        pytest.fail(f"CLI payload contract drift for {name}:\n{_diff(name, expected, normalized)}")
