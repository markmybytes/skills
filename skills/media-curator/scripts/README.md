# media-curator

Deterministic worker for media organization, episode NFO generation, subtitle
renaming, and verification. Agent skills may call this project, but file and API
operations stay deterministic here.

## Setup

```bash
uv sync --extra dev
```

## Commands

```bash
uv run media-curator qbit-list
uv run media-curator qbit-export <hash> release.torrent
uv run media-curator stage --source <qbit-path> --staging <media-staging>
uv run media-curator inventory <path>
uv run media-curator nfo <root> --mapping episode-map.json --dry-run
uv run media-curator organize <source> <candidate> --mapping episode-map.json --dry-run
uv run media-curator organize-movie <source> <library> --folder-name <movie-folder> --dry-run
uv run media-curator subtitles <staging> <candidate> --mapping episode-map.json --dry-run
uv run media-curator verify <candidate> --mapping episode-map.json
uv run media-curator verify-movie <library> --folder-name <movie-folder>
uv run media-curator promote --candidate <candidate-item> --destination <library-target>
uv run media-curator replace --candidate <candidate> --target <existing-show> --scope season --season 1
uv run media-curator status --campaign <campaign.json>
```

All workflow commands emit JSON. Errors return a non-zero exit status.

## Episode map

```json
{
  "series": {
    "title": "Show",
    "year": 2026,
    "tmdb_id": 123,
    "tvdb_id": 456,
    "anilist_id": 789
  },
  "episodes": [
    {
      "file": "Show - 01.mkv",
      "season": 1,
      "episode": 1,
      "title": "Episode One",
      "tmdb_episode_id": 321
    },
    {
      "file": "Show - SP01.mkv",
      "season": 0,
      "episode": 2,
      "title": "Special Two",
      "tmdb_episode_id": 654
    }
  ]
}
```

Season `0` is valid for specials. File paths must be safe relative paths.

## Verify

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
uv build
```

## Layout

```text
media_curator/   Python package
tests/unit/      Unit and workflow tests
```
