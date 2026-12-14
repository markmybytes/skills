# Notion schema

Database: `428494c3-1912-81c9-bc35-000b5d0b5b22`

Data source: `collection://428494c3-1912-81c9-bc35-000b5d0b5b22`

| Property | Type | Values |
|---|---|---|
| `名稱` | Title | User-provided target name |
| `類型` | Select | `電影`, `劇集` |
| `季度` | Number | Series season; blank for movies |
| `發佈年份` | Number | Release year of this Notion row: season release year for TV rows, movie release year for movies; blank when unknown. Not the show-level year in `episode-map.series.year`. |
| `狀態` | Select | Canonical: `待決定`, `待下載`, `下載中`, `下載完成`, `整理中`, `驗證中`, `完成`, `阻塞` |
| `Context` | Rich text | Agent state block |
| `Torrent 檔案` | Files | Exported `.torrent` |
| `TMDB ID` | Number | TMDB show id for `劇集` or movie id for `電影`; not a season or episode id; blank when ambiguous |
| `備注` | Rich text | User-owned notes |

## Ownership

Notion is reached over REST only: `https://api.notion.com` with
`Notion-Version: 2026-12-01`, using `MC_NOTION_TOKEN` and
`MC_NOTION_DATA_SOURCE_ID` from `scripts/.env`.

| Property | Writer |
|---|---|
| `名稱`, `類型`, `季度`, `發佈年份`, `TMDB ID`, `備注` | User |
| `狀態` | `task sync` for `下載完成`, `完成`, `阻塞`; `notion set-status` for `下載中`, `整理中`, `驗證中` |
| `Context` | `notion set-context` only; replaces the whole property |
| `Torrent 檔案` | `notion attach-torrent` only; one `.torrent`, max 20 MB |

Status ownership and the stage ladder are in `references/workflow.md`.

The live database may still expose the legacy select options `待字幕` and
`待配對`. They are unused by the canonical flow: no task writes them and no job
requires them. Leave the options in place rather than rewriting existing rows.

## Context block

`notion set-context` replaces the entire `Context` property with this block and
nothing else:

```text
Job ID:
Execution host:
Stage:
Next action:
qBit hash:
Paths:
Evidence:
Blockers:
Last result:
```

Do not overwrite `備注`. The agent never creates a row: a torrent with no
matching row is reported, matched on normalized title + season against
candidate rows, and stops on zero or multiple matches.
