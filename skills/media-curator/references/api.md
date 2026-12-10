# Service contracts

Copy `scripts/.env.sample` to `scripts/.env` and fill in the secrets. The CLI
auto-loads `.env` from the working directory; existing environment variables win.

## qBittorrent

Auth is layered: an optional proxy in front of qBittorrent (tinyauth/nginx) may
require HTTP Basic auth, while qBittorrent itself needs none, a cookie login, or
a Bearer API key.

Environment:

```text
MC_QBIT_URL
MC_QBIT_AUTH          # auto | none | cookie | bearer; default auto
MC_QBIT_API_KEY       # bearer mode
MC_QBIT_USER          # cookie mode
MC_QBIT_PASSWORD      # cookie mode
MC_QBIT_PROXY_USER    # optional proxy Basic auth
MC_QBIT_PROXY_PASSWORD
```

Modes:

- `auto`: bearer when `MC_QBIT_API_KEY` is set, else cookie when both
  `MC_QBIT_USER` and `MC_QBIT_PASSWORD` are set, else none.
- `none`: no qBittorrent auth; refuses stray credentials.
- `cookie`: POSTs `username`/`password` to `/api/v2/auth/login` as
  `application/x-www-form-urlencoded` and reuses the returned `SID` cookie.
  Works on qBittorrent < v5.2.
- `bearer`: sends `Authorization: Bearer <MC_QBIT_API_KEY>`; requires
  qBittorrent v5.2.0+/WebAPI v2.14.1+.

Proxy Basic auth needs both `MC_QBIT_PROXY_USER` and `MC_QBIT_PROXY_PASSWORD`.
Proxy Basic + cookie login is supported. Proxy Basic + Bearer is refused: a
single `Authorization` header cannot carry both schemes, so use cookie login
behind the proxy, a separate API ingress, or a proxy API-key header.

Every request sends `Referer` and `Origin`.

CLI:

```bash
media-curator qbittorrent list
media-curator qbittorrent list --complete
media-curator qbittorrent export <hash> <path>
media-curator status --source campaign --campaign-root <campaign-root>
```

`status --source` is a source selector (`all`, `notion`, `qbittorrent`,
`campaign`), not a filesystem path.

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

Ownership split (full table in `references/workflow.md`):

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
| Campaign `done` + verification passed + row not `阻塞`/`完成` | `完成` |
| qBit `error`/`missingFiles` + row not `阻塞`/`完成` | `阻塞` |
| `阻塞` + fresh qBit evidence that the fault is gone | clear to the applicable evidence status |
| Missing row or torrent | Report only |
| Notion `完成` | Never overwritten |

## tinyMediaManager

- Manual only.
- Do not call its API.
- Optional after `完成`.

## Jellyfin

- Optional after `完成`.
- May be triggered by the agent or the user.
- Do not block `完成` on Jellyfin results.
