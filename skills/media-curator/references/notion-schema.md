# Notion schema

Database: `428494c3-1912-81c9-bc35-000b5d0b5b22`

Data source: `collection://428494c3-1912-81c9-bc35-000b5d0b5b22`

| Property | Type | Values |
|---|---|---|
| `名稱` | Title | User-provided target name |
| `類型` | Select | `電影`, `劇集` |
| `季度` | Number | Series season; blank for movies |
| `發佈年份` | Number | Release year of this Notion row: season release year for TV rows, movie release year for movies; blank when unknown. Not the show-level year in `episode-map.series.year`. |
| `狀態` | Select | `待決定`, `待下載`, `下載中`, `下載完成`, `待字幕`, `待配對`, `整理中`, `驗證中`, `完成`, `阻塞` |
| `Context` | Rich text | Agent state block |
| `Torrent 檔案` | Files | Exported `.torrent` |
| `TMDB ID` | Number | TMDB show id for `劇集` or movie id for `電影`; not a season or episode id; blank when ambiguous |
| `備注` | Rich text | User-owned notes |

Status ownership and the stage ladder are in `references/workflow.md`.

## Context block

```text
Campaign ID:
Execution host:
Stage:
Next action:
qBit hash:
Paths:
Evidence:
Blockers:
Last result:
```

Do not overwrite `備注`.
