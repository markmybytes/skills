# Episode map contract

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

## Validation

- `series.title`: required non-empty string.
- `episodes`: non-empty array.
- `file`: safe relative path from the root passed to `inventory`, `nfo`,
  `organize`, and `verify`.
- Reject absolute paths, `..`, backslashes, and NUL bytes.
- `season`, `episode`: non-negative integers.
- `season: 0`: specials.
- `title`: required non-empty string.
- File paths: unique.
- `(season, episode)`: unique.
- Provider IDs: optional positive integers.
- `series.tmdb_id`: TMDB show id for TV or movie id for movies; never a season id.
- `tmdb_episode_id`: episode id only; not a substitute for `series.tmdb_id`.
- `series.year`: show-level year for TV or movie year for movies. Notion
  `發佈年份` is the season or movie release year; do not copy it here.

## Ambiguity report

Unresolved choices are an agent-written review aid, not a CLI artifact. The
CLI writes only `campaign.json`. Save the list beside the map when useful:

```json
{
  "items": [
    {
      "file": "Show - SP01.mkv",
      "candidates": [
        {"season": 0, "episode": 1, "title": "Special One"},
        {"season": 0, "episode": 2, "title": "Special Two"}
      ],
      "sources": ["https://example.com/wiki"],
      "confidence": 0.4,
      "reason": "Conflicting sequence"
    }
  ]
}
```

Stop until the user approves every item.
