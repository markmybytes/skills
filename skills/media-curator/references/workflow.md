# Workflow checklist

This is the only status↔stage↔task table. Other documents link here.

| Notion status | Job stage | Owner | Task / evidence |
|---|---|---|---|
| `待決定` | — | User | Todo row exists, no job yet |
| `待下載` | — | User | User adds the torrent |
| `下載中` | `download` | `notion set-status` (judgment) | `task bind` done, torrent running |
| `下載完成` | `download` | `task sync` (evidence) | qBittorrent reports complete |
| `整理中` | `stage`→`organize` | `notion set-status` (judgment) | Mapping approved; `task organize` succeeded |
| `驗證中` | `organize`→`verify` | `notion set-status` (judgment) | Candidate organized; `task verify` succeeded |
| `完成` | `done` | `task sync` (evidence) | Deploy succeeded and verification passed; terminal |
| `阻塞` | any | `task sync` (evidence) | qBittorrent error or missing files; cleared by fresh qBittorrent evidence |

`待字幕` and `待配對` are legacy statuses from the earlier subtitle flow. They are
not part of the canonical flow and no task writes them.

## State rules

- Stage ladder is monotonic: `download < stage < organize < verify < done`.
  Regressions are refused.
- The standard tasks are `sync`, `stage`, `organize`, `nfo`, `verify`, and
  `deploy`; subtitles are not a standard task.
- `task nfo` updates job artifacts but does not advance the stage.
- `task deploy` requires `verify_status == "passed"`.
- `task sync` may write `完成` only when the stage is `done` and verification
  passed. `完成` is terminal and never downgraded.
- `阻塞` may be cleared by qBittorrent evidence; `task sync` then applies the
  applicable evidence transition.
- `task sync` is the only writer of evidence transitions: `下載完成`, `完成`,
  `阻塞`.
- Judgment transitions `下載中`, `整理中`, `驗證中` are written only by
  `notion set-status`. `Context` is written only by `notion set-context`, and
  `Torrent 檔案` only by `notion attach-torrent`. All three support `--dry-run`
  and mutate only after user approval.
- `task subtitles series` and `task subtitles movie` are standalone auxiliary
  commands. They do not advance the stage and are never required for `Done`.
- No path writes `備注`. No path creates a Notion row.
- A torrent with no matching row is reported and never auto-created: attempt
  normalized title + season matching against candidate rows, then stop on zero
  or multiple matches.

## Jump rules

- Start from any stage when requested.
- Infer readiness from qBit, Notion, job, and filesystem evidence.
- Stop when evidence is insufficient.
- Process multiple releases sequentially.
