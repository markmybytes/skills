# Workflow reference

## Release states

```text
待決定 → 待下載 → 下載中 → 下載完成 → 待配對
→ 整理中 → 待字幕 → Metadata → 驗證中 → 完成
```

Any state may move to `阻塞`. Movies may skip `待配對`.

## Actor flow

```text
User → Notion → Worker → qBittorrent → Worker → Agent → User
→ media-curator → tinyMediaManager → Worker → Jellyfin → Notion
```

## Download gate

Treat a torrent as ready only when:

- `progress == 1`.
- `completion_on > 0`.
- `content_path` is stable.
- State is not `moving`, `checkingResumeData`, or another incomplete state.

Do not delete the torrent to free space before the file list and campaign state
are persisted.

## Mapping gate

The agent proposes; the user approves ambiguity. Each mapped file needs:

- Safe relative path.
- Explicit season and episode.
- Non-empty title.
- Unique `(season, episode)` pair.

Season `0` is valid for specials.

## tinyMediaManager manual checkpoint

Pause automation and ask the user to run tinyMediaManager manually:

1. `update`: import files; valid episode NFOs take precedence over filename
   parsing.
2. `scrape`: fetch metadata and artwork.
3. `readNfo`: restore explicit season/episode mapping after scraping.
4. `rename`: rename using the restored numbers.
5. `writeNfo`: persist final NFOs.

Do not call the TMM API. Keep the show unlocked during the NFO re-read. Resume
only after the user confirms the manual checkpoint is complete.
## Jellyfin gate

- Refresh metadata once per batch.
- Query the library after refresh.
- Confirm series identity, season, episode number, and playable path.
- Do not mark Notion `完成` before this check passes.

## Failure handling

| Failure | State |
|---|---|
| Torrent incomplete | `下載中` |
| Episode identity ambiguous | `待配對` |
| Subtitle missing or unpaired | `待字幕` |
| Destination conflict | `阻塞` |
| NFO mismatch | `阻塞` |
| Jellyfin item missing | `阻塞` |
| API rate limited | Stay in current state; retry after `Retry-After` |

Persist every transition in `events.jsonl` with timestamp, actor, action, and
result.
