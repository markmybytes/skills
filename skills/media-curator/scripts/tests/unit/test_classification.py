"""File classification tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from media_curator.classification import (
    ClassificationError,
    MediaRole,
    agent_classification,
    classify_extension,
    validate_classification,
)


def test_known_extension_fast_path(tmp_path: Path) -> None:
    video = tmp_path / "episode.mkv"
    video.touch()

    classification = classify_extension(video)

    assert classification.role is MediaRole.VIDEO
    assert classification.method == "extension"
    validate_classification(video, classification)


def test_unknown_extension_stays_unknown(tmp_path: Path) -> None:
    candidate = tmp_path / "episode.bin"
    candidate.touch()

    assert classify_extension(candidate).role is MediaRole.UNKNOWN


def test_agent_role_requires_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    candidate = tmp_path / "episode.bin"
    candidate.touch()
    classification = agent_classification(candidate, MediaRole.VIDEO, confidence=0.8)
    monkeypatch.setattr(
        "media_curator.classification.probe_role",
        lambda _path: MediaRole.VIDEO,
    )

    validate_classification(candidate, classification)


def test_agent_role_rejected_when_probe_disagrees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate = tmp_path / "episode.bin"
    candidate.touch()
    classification = agent_classification(candidate, MediaRole.VIDEO)
    monkeypatch.setattr(
        "media_curator.classification.probe_role",
        lambda _path: MediaRole.AUDIO,
    )

    with pytest.raises(ClassificationError, match="ffprobe detected audio"):
        validate_classification(candidate, classification)


def test_invalid_confidence_rejected(tmp_path: Path) -> None:
    with pytest.raises(ClassificationError, match="confidence"):
        agent_classification(tmp_path / "file.bin", MediaRole.VIDEO, confidence=2)
