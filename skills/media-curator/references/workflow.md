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

## tinyMediaManager order

Use three API requests:

1. `update` + `scrape`: import files and fetch metadata/artwork.
2. `readNfo`: restore explicit season/episode mapping after scraping.
3. `rename` + `writeNfo`: rename using restored numbers and persist final NFOs.

A single request is unsafe because tinyMediaManager reorders `readNfo` into the
update phase, before `scrape`.

For existing episodes, ordinary `update` is not enough; use `readNfo`. Keep the
show unlocked during the merge.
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
