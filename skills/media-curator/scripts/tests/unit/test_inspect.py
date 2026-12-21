"""Tests for media inspection (ffprobe/ffmpeg faked, no real binaries)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from media_curator.features import inspect as inspect_mod
from media_curator.features.inspect import (
    InspectError,
    SubtitleState,
    frames,
    probe,
    probe_available,
    subtitle_track_state,
)


def _fake_subprocess(run: object) -> SimpleNamespace:
    return SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired)


def _probe_json(subtitle_streams: int = 1, duration: str | None = "1425.5") -> str:
    streams: list[dict[str, object]] = [
        {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
        {"codec_type": "audio", "codec_name": "aac", "channels": 2, "language": "jpn"},
    ]
    for index in range(subtitle_streams):
        streams.append({"codec_type": "subtitle", "codec_name": f"sub{index}"})
    fmt: dict[str, object] = {"format_name": "matroska"}
    if duration is not None:
        fmt["duration"] = duration
    return json.dumps({"streams": streams, "format": fmt})


def _completed(cmd: list[str], code: int = 0, stdout: str = "", stderr: str = "") -> object:
    return subprocess.CompletedProcess(cmd, code, stdout=stdout, stderr=stderr)


def test_probe_available_reflects_which(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: None))
    assert probe_available() is False

    monkeypatch.setattr(
        inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "/usr/bin/ffprobe")
    )
    assert probe_available() is True


def test_probe_parses_metadata(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    media = tmp_path / "episode.mkv"
    media.touch()
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> object:
        calls.append(cmd)
        return _completed(cmd, stdout=_probe_json(subtitle_streams=2))

    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "ffprobe"))
    monkeypatch.setattr(inspect_mod, "subprocess", _fake_subprocess(fake_run))

    result = probe(media)

    assert result == {
        "runtime_seconds": 1425.5,
        "width": 1920,
        "height": 1080,
        "video_codec": "h264",
        "audio_streams": [{"codec": "aac", "channels": 2, "language": "jpn"}],
        "subtitle_stream_count": 2,
    }
    assert calls[0][0] == "ffprobe"
    assert "-print_format" in calls[0]
    assert "-show_format" in calls[0]
    assert "-show_streams" in calls[0]


def test_probe_missing_binary_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: None))
    with pytest.raises(InspectError, match="ffprobe"):
        probe(tmp_path / "episode.mkv")


def test_probe_failure_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "ffprobe"))
    monkeypatch.setattr(
        inspect_mod,
        "subprocess",
        _fake_subprocess(lambda cmd, **_: _completed(cmd, code=1, stderr="boom")),
    )

    with pytest.raises(InspectError, match="boom"):
        probe(tmp_path / "episode.mkv")


def test_probe_invalid_json_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "ffprobe"))
    monkeypatch.setattr(
        inspect_mod,
        "subprocess",
        _fake_subprocess(lambda cmd, **_: _completed(cmd, stdout="not json")),
    )

    with pytest.raises(InspectError, match="invalid JSON"):
        probe(tmp_path / "episode.mkv")


def test_frames_uses_fractional_positions_and_seeks_before_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "episode.mkv"
    media.touch()
    out_dir = tmp_path / "frames"
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> object:
        calls.append((cmd, kwargs))
        return _completed(cmd)

    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "ffmpeg"))
    monkeypatch.setattr(inspect_mod, "subprocess", _fake_subprocess(fake_run))

    outputs = frames(media, [0.0, 0.5, 1.0], out_dir, runtime_seconds=100.0)

    assert outputs == [
        out_dir / "frame_0.jpg",
        out_dir / "frame_50.jpg",
        out_dir / "frame_100.jpg",
    ]
    assert [cmd[cmd.index("-ss") + 1] for cmd, _ in calls] == ["0.000", "50.000", "100.000"]
    for cmd, kwargs in calls:
        assert cmd.index("-ss") < cmd.index("-i")
        assert cmd[cmd.index("-frames:v") + 1] == "1"
        assert "640" in cmd[cmd.index("-vf") + 1]
        assert kwargs.get("shell", False) is False
        assert kwargs.get("timeout") == 60


def test_frames_uses_probe_runtime_when_not_given(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media = tmp_path / "episode.mkv"
    media.touch()
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> object:
        calls.append(cmd)
        if cmd[0] == "ffprobe":
            return _completed(cmd, stdout=_probe_json(duration="60"))
        return _completed(cmd)

    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda name: name))
    monkeypatch.setattr(inspect_mod, "subprocess", _fake_subprocess(fake_run))

    frames(media, [0.25], tmp_path / "out")

    ffmpeg_cmd = next(cmd for cmd in calls if cmd[0] == "ffmpeg")
    assert ffmpeg_cmd[ffmpeg_cmd.index("-ss") + 1] == "15.000"


def test_frames_missing_ffmpeg_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        inspect_mod,
        "shutil",
        SimpleNamespace(which=lambda name: None if name == "ffmpeg" else "ffprobe"),
    )
    with pytest.raises(InspectError, match="ffmpeg"):
        frames(tmp_path / "episode.mkv", [0.5], tmp_path / "out", runtime_seconds=10.0)


def test_frames_missing_runtime_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda name: name))
    monkeypatch.setattr(
        inspect_mod,
        "subprocess",
        _fake_subprocess(lambda cmd, **_: _completed(cmd, stdout=_probe_json(duration=None))),
    )

    with pytest.raises(InspectError, match="runtime unknown"):
        frames(tmp_path / "episode.mkv", [0.5], tmp_path / "out")


def test_frames_missing_ffprobe_without_runtime_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        inspect_mod,
        "shutil",
        SimpleNamespace(which=lambda name: "ffmpeg" if name == "ffmpeg" else None),
    )
    with pytest.raises(InspectError, match="ffprobe"):
        frames(tmp_path / "episode.mkv", [0.5], tmp_path / "out")


def test_frames_rejects_out_of_range_position(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda name: name))
    with pytest.raises(ValueError, match="between 0 and 1"):
        frames(tmp_path / "episode.mkv", [1.5], tmp_path / "out", runtime_seconds=10.0)


def test_frames_ffmpeg_failure_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_run(cmd: list[str], **kwargs: object) -> object:
        if cmd[0] == "ffmpeg":
            return _completed(cmd, code=1, stderr="bad seek")
        return _completed(cmd)

    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda name: name))
    monkeypatch.setattr(inspect_mod, "subprocess", _fake_subprocess(fake_run))

    with pytest.raises(InspectError, match="bad seek"):
        frames(tmp_path / "episode.mkv", [0.5], tmp_path / "out", runtime_seconds=10.0)


def test_subtitle_state_verified_from_probe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "ffprobe"))
    monkeypatch.setattr(
        inspect_mod,
        "subprocess",
        _fake_subprocess(lambda cmd, **_: _completed(cmd, stdout=_probe_json(subtitle_streams=2))),
    )

    result = subtitle_track_state(tmp_path / "Show S01E01.mkv")

    assert result == SubtitleState("verified", "embedded streams: 2")


def test_subtitle_state_probe_zero_streams_is_verified_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "ffprobe"))
    monkeypatch.setattr(
        inspect_mod,
        "subprocess",
        _fake_subprocess(lambda cmd, **_: _completed(cmd, stdout=_probe_json(subtitle_streams=0))),
    )

    result = subtitle_track_state(tmp_path / "Show [内嵌] S01E01.mkv")

    assert result == SubtitleState("verified", "embedded streams: 0")


@pytest.mark.parametrize(
    ("name", "token"),
    [
        ("Show SRTx2 S01E01.mkv", "SRTx2"),
        ("Show ASSx2 S01E01.mkv", "ASSx2"),
        ("Show SRT S01E01.mkv", "SRT"),
        ("Show ASS S01E01.mkv", "ASS"),
        ("Show 内嵌 S01E01.mkv", "内嵌"),
        ("Show 内封 S01E01.mkv", "内封"),
        ("Show Sub(EN) S01E01.mkv", "Sub("),
        ("Show CHS&CHT S01E01.mkv", "CHS&CHT"),
        ("Show 簡日 S01E01.mkv", "簡日"),
    ],
)
def test_subtitle_state_inferred_from_filename_without_ffprobe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str, token: str
) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: None))

    result = subtitle_track_state(tmp_path / name)

    assert result == SubtitleState("inferred", f"filename tag: {token}")


@pytest.mark.parametrize("name", ["Show 外挂 S01E01.mkv", "Show 外掛 S01E01.mkv"])
def test_subtitle_state_external_marker_is_uninferable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str
) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: None))

    result = subtitle_track_state(tmp_path / name)

    assert result == SubtitleState("uninferable", "external-sidecar marker")


def test_subtitle_state_no_tag_is_uninferable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: None))

    result = subtitle_track_state(tmp_path / "Show S01E01.mkv")

    assert result == SubtitleState("uninferable", "no tag evidence")


def test_subtitle_state_probe_failure_falls_back_to_filename(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(inspect_mod, "shutil", SimpleNamespace(which=lambda _name: "ffprobe"))
    monkeypatch.setattr(
        inspect_mod,
        "subprocess",
        _fake_subprocess(lambda cmd, **_: _completed(cmd, code=1, stderr="probe failed")),
    )

    result = subtitle_track_state(tmp_path / "Show [内嵌] S01E01.mkv")

    assert result == SubtitleState("inferred", "filename tag: 内嵌")
