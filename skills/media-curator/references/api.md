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
media-curator status --source job --job-root <job-root>
```

`status --source` is a source selector (`all`, `notion`, `qbittorrent`,
`job`), not a filesystem path.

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

REST only. Base URL `https://api.notion.com`; every request sends
`Notion-Version: 2026-12-01`.

Environment (secrets live only in `scripts/.env`):

```text
MC_NOTION_TOKEN
MC_NOTION_DATA_SOURCE_ID
```

Commands and endpoints:

| Command | Endpoint | Writes |
|---|---|---|
| `notion list` | `POST /v1/data_sources/{MC_NOTION_DATA_SOURCE_ID}/query` | — |
| `notion set-status <page-id> 下載中\|整理中\|驗證中` | `PATCH /v1/pages/{page-id}`, `狀態` select | judgment status |
| `notion set-context <page-id> --file <context-file>` | `PATCH /v1/pages/{page-id}`, `Context` rich text | whole `Context` block |
| `notion attach-torrent <page-id> <torrent-file>` | file upload, then `PATCH /v1/pages/{page-id}`, `Torrent 檔案` | one `.torrent`, max 20 MB |
| `task sync` | `PATCH /v1/pages/{page-id}`, `狀態` select | evidence status |

Ownership split (full table in `references/workflow.md`):

- `task sync` is the only writer of evidence transitions: `下載完成`, `完成`,
  `阻塞`.
- `notion set-status` sets only judgment statuses: `下載中`, `整理中`, `驗證中`.
- `notion set-context` replaces the entire `Context` property; the agent writes
  only the agreed block and never `備注`.
- `notion attach-torrent` uploads one `.torrent` (max 20 MB) into `Torrent 檔案`.
- `notion list` is the read command; re-fetch pages before downloading attached
  files.
- The three write commands support `--dry-run`. The dry-run JSON is the plan
  artifact, and mutating runs happen only after user approval.
- Nothing else writes to Notion: no ad-hoc REST payloads, no other property, no
  row creation.
- `task subtitles series` and `task subtitles movie` are auxiliary standalone
  commands; they are outside the standard pipeline and never required.
- Use database `428494c3-1912-81c9-bc35-000b5d0b5b22`.
- Never expose tokens.

`task sync` safe transitions:

| Evidence | Action |
|---|---|
| qBit complete + `待下載`/`下載中` | `下載完成` |
| Job `done` + verification passed + row not `阻塞`/`完成` | `完成` |
| qBit `error`/`missingFiles` + row not `阻塞`/`完成` | `阻塞` |
| `阻塞` + fresh qBit evidence that the fault is gone | clear to the applicable evidence status |
| Missing row or torrent | Report only; never create a row, stop on zero or multiple normalized title + season candidates |
| Notion `完成` | Never overwritten |

## tinyMediaManager

- Manual only.
- Do not call its API.
- Optional after `完成`.

## Jellyfin

- Optional after `完成`.
- May be triggered by the agent or the user.
- Do not block `完成` on Jellyfin results.
