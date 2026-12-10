# Workflow checklist

This is the only status↔stage↔task table. Other documents link here.

| Notion status | Campaign stage | Owner | Task / evidence |
|---|---|---|---|
| `待決定` | — | Agent + Notion MCP | Todo row exists, no campaign yet |
| `待下載` | — | Agent + Notion MCP | User adds the torrent |
| `下載中` | `download` | Notion MCP (judgment) | `task bind` done, torrent running |
| `下載完成` | `download` | `task sync` (evidence) | qBittorrent reports complete |
| `待字幕` | `stage` | `task sync` (evidence) | `task stage` succeeded |
| `待配對` | `stage` | Notion MCP (judgment) | Subtitle input ready or `no subtitles` |
| `整理中` | `stage`→`organize` | Notion MCP (judgment) | Mapping approved; `task organize` succeeded |
| `驗證中` | `organize`→`verify` | Notion MCP (judgment) | Candidate organized; `task verify` succeeded |
| `完成` | `done` | `task sync` (evidence) | Deploy succeeded and verification passed; terminal |
| `阻塞` | any | `task sync` (evidence) | qBittorrent error or missing files; cleared by fresh qBittorrent evidence |

## State rules

- Stage ladder is monotonic: `download < stage < organize < verify < done`.
  Regressions are refused.
- `task nfo` and `task subtitles` update campaign artifacts but do not advance
  the stage.
- `task deploy` requires `verify_status == "passed"`.
- `task sync` may write `完成` only when the stage is `done` and verification
  passed. `完成` is terminal and never downgraded.
- `阻塞` may be cleared by qBittorrent evidence; `task sync` then applies the
  applicable evidence transition.
- `task sync` owns evidence transitions only: `下載完成`, `待字幕`, `完成`,
  `阻塞`.
- Notion MCP owns judgment transitions: `下載中`, `待配對`, `整理中`, `驗證中`,
  plus `Context` and `Torrent 檔案`.
- Neither path writes `備注`.

## Jump rules

- Start from any stage when requested.
- Infer readiness from qBit, Notion, campaign, and filesystem evidence.
- Stop when evidence is insufficient.
- Process multiple releases sequentially.
