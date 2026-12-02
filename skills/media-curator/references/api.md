# Service contracts

Copy `scripts/.env.sample` to `scripts/.env` and fill in the secrets. The CLI
auto-loads `.env` from the working directory; existing environment variables win.

## qBittorrent

Requires qBittorrent v5.2.0+/WebAPI v2.14.1+ only when using an API key.
Requests send `Authorization: Bearer <MC_QBIT_API_KEY>` when that variable is
set and non-empty; otherwise the header is omitted for unauthenticated access.

Environment:

```text
MC_QBIT_URL
MC_QBIT_API_KEY   # optional
```

CLI:

```bash
media-curator qbittorrent list
media-curator qbittorrent list --complete
media-curator qbittorrent export <hash> <path>
```

Complete states:

```text
uploading
stalledUP
forcedUP
queuedUP
pausedUP
stoppedUP
```

Require `progress == 1` and `completion_on > 0`.

## Notion

Environment:

```text
MC_NOTION_TOKEN
MC_NOTION_DATA_SOURCE_ID
```

Ownership split:

- `task sync` owns evidence transitions: `下載完成`, `待字幕`, `完成`, `阻塞`.
- Notion MCP may set only judgment statuses: `下載中`, `待配對`, `整理中`,
  `驗證中`.
- Notion MCP owns page reads, `Context` updates, and `Torrent 檔案` upload.
- Never write `備注` with either path.
- Use database `428494c3-1912-81c9-bc35-000b5d0b5b22`.
- Re-fetch pages before downloading attached files.
- Never expose tokens.

`task sync` safe transitions:

| Evidence | Action |
|---|---|
| qBit complete + `待下載`/`下載中` | `下載完成` |
| Campaign staged + `下載完成` | `待字幕` |
| Campaign done + row not `阻塞`/`完成` | `完成` |
| qBit `error`/`missingFiles` + row not `阻塞`/`完成` | `阻塞` |
| Missing row or torrent | Report only |
| Notion `阻塞`/`完成` | Never overwritten |

## tinyMediaManager

- Manual only.
- Do not call its API.
- Optional after `完成`.

## Jellyfin

- Optional after `完成`.
- May be triggered by the agent or the user.
- Do not block `完成` on Jellyfin results.
