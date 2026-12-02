# Episode map reference

## Schema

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

## Rules

- `series.title` is required and non-empty.
- `episodes` must be a non-empty array.
- `file` must be a safe relative path.
- Absolute paths, `..`, backslashes, and NUL bytes are rejected.
- `season` and `episode` are non-negative integers.
- `season: 0` is valid for specials.
- `title` is required and XML-escaped when written.
- File paths must be unique.
- `(season, episode)` pairs must be unique.
- Provider IDs are optional positive integers.

## Mapping guidance

- Treat the raw torrent name as evidence, not as a path.
- Preserve the source filename until tinyMediaManager performs the final rename.
- Use TMDB/TVDB/AniList identities to disambiguate similarly named series.
- Do not infer absolute-to-aired conversion from filename numbers alone.
- Put unresolved choices in the ambiguity report instead of inventing a mapping.
