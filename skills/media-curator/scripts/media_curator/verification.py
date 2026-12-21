"""Local verification for mapped media libraries."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from media_curator.mapping import EpisodeMap


@dataclass
class VerificationResult:
    """Result of verifying one mapped library."""

    checked: list[str]
    errors: list[str]


def verify_mapped_library(candidate_root: Path, episode_map: EpisodeMap) -> VerificationResult:
    """Verify expected video paths and NFO contents in one series candidate root."""
    candidate_root = candidate_root.resolve()
    series_dir = candidate_root
    checked: list[str] = []
    errors: list[str] = []

    for episode in episode_map.episodes:
        video = series_dir / f"Season {episode.season:02d}" / Path(episode.file).name
        checked.append(str(video))
        if not video.is_file():
            errors.append(f"Missing video: {video}")
            continue

        nfo = video.with_suffix(".nfo")
        if not nfo.is_file():
            errors.append(f"Missing NFO: {nfo}")
            continue

        try:
            root = ET.parse(nfo).getroot()
        except (ET.ParseError, OSError) as exc:
            errors.append(f"Invalid NFO {nfo}: {exc}")
            continue

        expected = {
            "title": episode.title,
            "season": str(episode.season),
            "episode": str(episode.episode),
        }
        for tag, value in expected.items():
            if root.findtext(tag) != value:
                errors.append(
                    f"NFO mismatch {nfo}: {tag}={root.findtext(tag)!r}, expected {value!r}"
                )

        episode_end_text = root.findtext("episodenumberend")
        if episode.episode_end is None:
            if episode_end_text is not None:
                errors.append(
                    f"NFO mismatch {nfo}: episodenumberend={episode_end_text!r}, expected no tag"
                )
        elif episode_end_text is None:
            errors.append(
                f"NFO mismatch {nfo}: episodenumberend missing, expected {episode.episode_end!r}"
            )
        else:
            try:
                parsed_end = int(episode_end_text.strip())
            except ValueError:
                errors.append(
                    f"NFO mismatch {nfo}: episodenumberend={episode_end_text!r}, expected integer"
                )
            else:
                if parsed_end != episode.episode_end:
                    errors.append(
                        f"NFO mismatch {nfo}: episodenumberend={parsed_end!r}, "
                        f"expected {episode.episode_end!r}"
                    )

        if episode.tmdb_episode_id is not None:
            unique_id = root.find("uniqueid[@type='tmdb']")
            if unique_id is None or unique_id.text != str(episode.tmdb_episode_id):
                errors.append(f"NFO mismatch {nfo}: tmdb episode id")

    return VerificationResult(checked=checked, errors=errors)
