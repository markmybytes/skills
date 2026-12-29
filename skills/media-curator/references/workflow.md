# Workflow contract

The single owner for pipeline behavior: status↔stage↔task table, flow,
service contracts, and deploy mechanics. Data shapes (paths, job file,
episode map, layout) are in `formats.md`. Judgement knowledge is in
`analysis.md`. The doc map is `README.md`.

**Contents**

- Status↔stage↔task
- State rules
- Jump rules
- Participants
- Flowchart
- Services
- Deploy

## Status↔stage↔task

| Notion status | Job stage | Owner | Task / evidence |
|---|---|---|---|
| `tbc` | — | User | Todo row exists, no job yet |
| `todo` | — | User | User adds the torrent |
| `downloading` | `download` | `notion set-status` (judgment) | `task bind` done, torrent running |
| `downloaded` | `download` | `task sync` (evidence) | qBittorrent reports complete |
| `organizing` | `stage`→`organize` | `notion set-status` (judgment) | Mapping approved. `task organize` succeeded |
| `verifying` | `organize`→`verify` | `notion set-status` (judgment) | Candidate organized. `task verify` succeeded |
| `done` | `done` | `task sync` (evidence) | Deploy succeeded and verification passed. Terminal |
| `blocked` | any | `task sync` (evidence) | qBittorrent error or missing files. Cleared by fresh qBittorrent evidence |

`待字幕` and `待配對` are legacy statuses from the earlier subtitle flow. They are
not part of the canonical flow and no task writes them.

## State rules

- Stage ladder is monotonic: `download < stage < organize < verify < done`.
  The CLI refuses regressions.
- The standard tasks are `sync`, `stage`, `organize`, `nfo`, `verify`, and
  `deploy`. Subtitles are not a standard task.
- `task nfo` updates job artifacts but does not advance the stage.
- `task deploy` requires `verify_status == "passed"`.
- `task sync` may write `done` only when the stage is `done` and verification
  passed. `done` is terminal and never downgraded.
- `blocked` may be cleared by qBittorrent evidence. `task sync` then applies the
  applicable evidence transition.
- `task sync` is the only writer of evidence transitions: `downloaded`, `done`,
  `blocked`.
- The agent writes judgment transitions `downloading`, `organizing`, `verifying` only
  through `notion set-status`. It writes `Context` only through
  `notion set-context`, and `Torrent 檔案` only through
  `notion attach-torrent`. All three support `--dry-run` and mutate only
  after user approval. `set-context` replaces the whole property: every write
  must carry the accumulated block, never a delta.
- `task subtitles series` and `task subtitles movie` are standalone auxiliary
  commands. They do not advance the stage and are never required for `Done`.
- No path writes `備注`. No path creates a Notion row silently. Row creation
  requires the approved `notion row-create` flow : dry-run
  prints the planned properties, the user approves, then the run creates the
  page.
- A torrent with no matching row: attempt normalized title + season matching
  against candidate rows. On zero matches present the release facts and
  propose row creation for user approval, then stop until decided. On
  multiple matches ask the user and stop.

## Jump rules

- Start from any stage when requested.
- Infer readiness from qBit, Notion, job, and filesystem evidence.
- Stop when evidence is insufficient.
- Process multiple releases sequentially.

## Participants

| 參與者 | 責任 |
|---|---|
| 用戶 | 建立 todo row、揀 torrent、啟動 qBit、批准模糊 mapping 同替換、執行可選手動 scrape |
| Agent | 匹配 torrent 同 row、研究集數身份、要求批准、用 `notion set-context` 寫 `Context`、可選觸發 Jellyfin scan |
| `media-curator` CLI | 確定性 qBit export、staging、`task sync` 狀態、`notion list`／`set-status`／`set-context`／`attach-torrent`、檔案放置、NFO、驗證、deploy new／replace |
| qBittorrent | 下載同做種狀態 |
| Notion | 意圖、狀態、Context、`.torrent` 附件 |
| 手動 scraper（用戶自選工具） | 可選手動 metadata／artwork enrichment |
| Jellyfin | 可選 library scan 同播放驗證 |

## Flowchart

```mermaid
flowchart TD
    E0[入口：已有 Notion todo rows] --> W0[等待用戶加 qBit torrent]
    W0 -->|已加 torrent| M[匹配 qBit torrent 同 Notion row]

    E1[入口：qbittorrent list 或 process completed torrents] --> M
    M --> MC{只有一個高信心匹配？}
    MC -->|沒有匹配| IG[報告事實＋建議開 row；批准後建立]
    MC -->|多個匹配| AM[要求用戶選擇 row]
    AM --> M
    MC -->|一個匹配| EX[從 qBit export .torrent]

    EX --> AT[CLI notion attach-torrent（dry-run 後批准）]
    AT --> CP[CLI task bind 建立 job.json]
    CP --> DL[CLI notion set-status：downloading]
    DL --> QC{qBit 已完成？}

    QC -->|未完成| WD[等待；保持 downloading]
    QC -->|錯誤或缺少檔案| BD[Notion：blocked]
    QC -->|已完成| DC[Notion：downloaded]

    DC --> ST[Stage：copy qBit content 去 media staging]
    E2[入口：檔案已 staging] --> ST
    ST -->|Copy 失敗| BS[Notion：blocked]
    ST -->|成功| INV[Inventory staging]
    E3[入口：organize request] --> INV
    INV --> MAP[Agent 建立 episode-map.json 或 movie 計劃]
    MAP --> MA{需要批准？}

    MA -->|需要| AP[用戶批准 mapping]
    AP --> MAP
    MA -->|不需要| TY{Jellyfin kind？agent 按 release 結構判定}

    TY -->|series| NFO[生成 episode NFO]
    NFO --> ORG[整理 series candidate]
    ORG -->|衝突| BC[Notion：blocked]
    ORG -->|成功| VER[驗證 series candidate]

    TY -->|movie| MOV[整理 movie candidate]
    MOV -->|衝突| BC
    MOV -->|成功| VMOV[驗證 movie candidate]

    E4[入口：verify request] --> VER
    E4 --> VMOV
    VER -->|失敗| BV[Notion：blocked]
    VMOV -->|失敗| BV
    VER -->|通過| EXIST{Library 已有 folder？}
    VMOV -->|通過| EXIST

    EXIST -->|新 series 或 movie| PROM[deploy new：將 candidate promote 入 library]
    E5[入口：promote request] --> PROM
    PROM -->|Rename 失敗| BP[Notion：blocked]
    PROM -->|成功| DONE

    EXIST -->|已有 series| REP[準備 replacement；判定見 analysis.md 矩陣]
    E6[入口：replace request] --> REP
    REP -->|範圍或目標不清楚| AR[要求用戶批准 replacement]
    AR --> REP
    REP -->|Rename 失敗| BR[Notion：blocked；可行時 rollback]
    REP -->|成功| DONE

    E7[入口：candidate 已驗證或 done request] --> DONE
    DONE --> POST{Done 後可選工作？}
    POST -->|沒有| END[出口：done]
    POST -->|scrape| SC[用戶手動執行 scraper]
    SC --> JF[可選 Jellyfin scan]
    POST -->|只做 Jellyfin| JF
    JF --> END
```

Entries:

| 入口 | 觸發方式 | 必要證據 | 第一個動作 |
|---|---|---|---|
| `target` | 用戶建立或查看 todo row | Notion row 存在 | 等 torrent；不操作 qBit |
| `download` | 用戶已加 qBit torrent 或要求同步 | qBit URL／auth config；Notion row candidates | 匹配 torrent 同單一 row；`task bind` |
| `process-completed` | 用戶要求處理所有已完成 torrent | qBit list；Notion rows | 一次處理一支已完成 torrent |
| `stage` | qBit torrent 已完成 | 完整 qBit state；qBit→本機 path mapping | Copy 去 media staging |
| `organize` | 檔案已搬到 media staging | Staging root；mapping | Inventory 後整理 |
| `verify` | Candidate 已存在 | Candidate root；mapping 或 movie folder name | 執行本地驗證 |
| `deploy new` | 新 series／movie candidate 已通過驗證 | Candidate path；不存在嘅 destination | Rename candidate 入 library |
| `deploy replace` | 已有 series candidate 已通過驗證 | Target show；scope；用戶批准 | 繼承、backup、swap（語義見 §Deploy） |
| `done` | Candidate 已驗證並放入 library | Verify report；最終路徑 | `task sync` 應用 `done` |
| `post-done` | 用戶要做 metadata 或 library scan | 手動 scrape 確認或 Jellyfin config | 執行可選手動／自動步驟 |

Exits:

| 出口 | 意思 | Notion 狀態 | 恢復動作 |
|---|---|---|---|
| `WAIT_TORRENT` | Todo 存在但未揀 torrent | `tbc` 或 `todo` | 用戶加 torrent 入 qBit |
| `IGNORE_UNRELATED` | qBit torrent 沒有匹配 tracked row | 不變 | 不需要 |
| `WAIT_MATCH` | 多個 Notion rows 匹配 | 不變 | 用戶選擇 row |
| `WAIT_DOWNLOAD` | qBit torrent 未完成 | `downloading` | 完成後重跑 `stage` |
| `BLOCK_DOWNLOAD` | qBit error、missing files 或未知狀態 | `blocked` | 用戶修復 qBit |
| `WAIT_MAPPING` | 集數身份需要批准 | `organizing` | 用戶批准 mapping |
| `BLOCK_CONFLICT` | Destination 或 basename 衝突 | `blocked` | 用戶解決衝突 |
| `BLOCK_VERIFY` | Candidate video／NFO 驗證失敗 | `blocked` | 重跑 organize 或修正 mapping |
| `WAIT_REPLACE` | Replacement scope／target 未批准 | `verifying` | 用戶批准 replacement |
| `BLOCK_RENAME` | Promote／replace rename 失敗 | `blocked` | 需要時 restore backup；重試 |
| `DONE` | 檔案整理完成 | `done` | 可選手動 scrape／Jellyfin |
| `POST_DONE` | 手動 scrape／Jellyfin 已完成 | `done` | 不需要 |

判斷條件（qBit 完成條件、匹配規則、整理規則、TMDB 規則、Done 條件）
喺 `SKILL.md` 各節 — 呢度唔重複。

## Services

### qBittorrent

qBittorrent auth layers in three optional parts. The proxy (tinyauth/nginx)
may require HTTP Basic auth. qBittorrent itself needs none, a cookie login, or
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

- `auto`: bearer when `MC_QBIT_API_KEY` exists, else cookie when both
  `MC_QBIT_USER` and `MC_QBIT_PASSWORD` exist, else none.
- `none`: no qBittorrent auth. The CLI refuses stray credentials.
- `cookie`: POSTs `username`/`password` to `/api/v2/auth/login` as
  `application/x-www-form-urlencoded` and reuses the returned `SID` cookie.
  Works on qBittorrent < v5.2.
- `bearer`: sends `Authorization: Bearer <MC_QBIT_API_KEY>`. Requires
  qBittorrent v5.2.0+/WebAPI v2.14.1+.

Proxy Basic auth needs both `MC_QBIT_PROXY_USER` and `MC_QBIT_PROXY_PASSWORD`.
The CLI supports Proxy Basic + cookie login. The CLI refuses Proxy Basic +
Bearer: a single `Authorization` header cannot carry both schemes. Use cookie
login behind the proxy, a separate API ingress, or a proxy API-key header.

Every request sends `Referer` and `Origin`.

CLI:

```bash
media-curator qbittorrent list
media-curator qbittorrent list --complete
media-curator qbittorrent export <hash> <path>
media-curator qbittorrent files <hash>
media-curator status --source job --runtime-root <runtime-root>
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

### Notion

REST only. Base URL `https://api.notion.com`. Every request sends
`Notion-Version: 2026-12-01`. Credentials come from `MC_NOTION_TOKEN` and
`MC_NOTION_DATA_SOURCE_ID` in the loaded env files (`SKILL.md` §Environment).

Database: `428494c3-1912-81c9-bc35-000b5d0b5b22`
Data source: `collection://428494c3-1912-81c9-bc35-000b5d0b5b22`

Schema:

| Property | Type | Values |
|---|---|---|
| `名稱` | Title | User-provided target name |
| `Destination` | Select | User-defined values. Where a release goes. Never the Jellyfin kind. `notion list` emits this field as row key `destination`. |
| `季度` | Number | Series season. Blank for movies |
| `發佈年份` | Number | Release year of this Notion row: season release year for TV rows, movie release year for movies. Blank when unknown. Not the show-level year in the episode map `series.year`. |
| `狀態` | Select | Canonical: `tbc`, `todo`, `downloading`, `downloaded`, `organizing`, `verifying`, `done`, `blocked` |
| `Context` | Rich text | Agent state block |
| `Torrent 檔案` | Files | Exported `.torrent` |
| `TMDB ID` | Number | TMDB id for the release: show id for a series release, movie id for a movie release. Never a season or episode id. Blank when ambiguous |
| `備注` | Rich text | User-owned notes |

Property ownership: `名稱`, `Destination`, `季度`, `發佈年份`, `TMDB ID`, `備注` are
user-owned. Only `task sync` (evidence) and `notion set-status` (judgment)
write `狀態`, per the table above. Only `notion set-context` writes `Context`,
whole-block. Only `notion attach-torrent` writes `Torrent 檔案`. The live
database may still expose the legacy select options `待字幕` and `待配對`. No
task writes them — leave them in place.

Commands and endpoints:

| Command | Endpoint | Writes |
|---|---|---|
| `notion list [--status <狀態>] [--destination <value>]` | `POST /v1/data_sources/{MC_NOTION_DATA_SOURCE_ID}/query` | — |
| `notion set-status <page-id> downloading\|organizing\|verifying` | `PATCH /v1/pages/{page-id}`, `狀態` select | judgment status |
| `notion set-context <page-id> --file <context-file>` | `PATCH /v1/pages/{page-id}`, `Context` rich text | whole `Context` block |
| `notion attach-torrent <page-id> <torrent-file>` | file upload, then `PATCH /v1/pages/{page-id}`, `Torrent 檔案` | one `.torrent`, max 20 MB |
| `notion row-create --title <t> --destination <value> [--season N] [--year N] [--tmdb-id N]` | `POST /v1/pages`, parent data source | one row, after dry-run + user approval  |
| `task sync` | `PATCH /v1/pages/{page-id}`, `狀態` select | evidence status |

`task sync` safe transitions:

| Evidence | Action |
|---|---|
| qBit complete + `todo`/`downloading` | `downloaded` |
| Job `done` + verification passed + row not `blocked`/`done` | `done` |
| qBit `error`/`missingFiles` + row not `blocked`/`done` | `blocked` |
| `blocked` + fresh qBit evidence that the fault is gone | clear to the applicable evidence status |
| Missing row or torrent | Zero matches: report facts + row-creation proposal, stop until user decides . Multiple matches: ask, stop. Never create a row silently |
| Notion `done` | Never overwritten |

Context block — `notion set-context` replaces the entire `Context` property
with this block and nothing else. Every write carries the accumulated block —
never a delta, otherwise a later write overwrites the earlier record:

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

Do not overwrite `備注`. The agent does not create a row silently. Zero-match
torrents get a row-creation proposal and proceed only after explicit user
approval via `notion row-create`.

### Manual scraper

- User-run metadata tool, optional after `done`. The CLI never calls it.
- NFOs already carry the authoritative season and episode numbers, so a scraper pass cannot renumber the release.

### Jellyfin

- Optional after `done`.
- May be triggered by the agent or the user.
- Do not block `done` on Jellyfin results.

## Deploy

Supported execution:

- Local filesystem.
- SMB or network mount exposed as a normal filesystem path.
- Windows, macOS, or Linux agent hosts.

Required paths: `source_path`, `staging_root`, `candidate_root` (outside the
active Jellyfin library), `library_root`, `runtime_root` — see `formats.md`.

Notion setup: REST per §Services. Share database
`428494c3-1912-81c9-bc35-000b5d0b5b22` with the integration or reads and
writes fail. Tokens stay in loaded env files. Never in prompts, job state,
or `Context`.

Transfer rules:

- qBittorrent to staging: `copy` into `<name>.part`, then an atomic
  same-directory rename to the final name. The qBittorrent source is never
  deleted.
- Staging is restart-safe: the CLI skips an existing final file with the same
  size and rejects a different size. It deletes leftover `.part` files and
  re-copies them. A free-space pre-flight refuses a copy that cannot fit. The
  CLI refuses case-fold collisions.
- Organize refuses to run while any `.part` file remains in staging.
- Organize within the media filesystem: `move` by default. `copy` is optional
  with a free-space pre-flight.
- Stop when rename fails.

### Deploy new

```bash
media-curator task deploy new \
  --candidate-root <item> \
  --destination-root <library-target> \
  --job <job.json> [--dry-run]
```

- `destination_root` must not exist.

### Deploy replace

```bash
media-curator task deploy replace \
  --candidate-root <item> \
  --target-root <existing-target> \
  --scope season --season <n> \
  --job <job.json> [--delete]
```

Season scope (default):

- Destination season folder **exists** → backup + swap. The CLI renames the
  target season folder to `.backup-YYYYMMDD-HHMMSS`, then renames the
  candidate season folder into its place.
- Destination season folder **missing** → **pure add**: no backup (nothing to
  back up). The CLI promotes the candidate season folder directly into
  `target_root/Season {n:02d}` (always zero-padded). Dry-run reports
  `backup = null` plus 「新增，冇 backup」.
- Inheritance (season scope): the CLI copies missing episode NFOs and artwork
  from the target into the candidate before the swap. It matches them by the
  same relative path inside the swapped season. Show-level inheritance
  (`tvshow.nfo` and root artwork from the target show root) is **not**
  performed — the target show root is never touched by a season swap.
- The CLI rolls back a failed promotion to the target when possible.

Series scope (explicit approval required. Whole-show swap):

- Candidate replaces the entire show folder. Backup + swap as above.
- All missing-file rules apply across the whole show tree.

`--delete`:

- `--delete` deletes nothing. It permits the replacement when the candidate
  lacks files the target has. The CLI moves those target-unique files into the
  backup and never deletes them. Backups are never deleted automatically.
- Without it, the CLI refuses a candidate that lacks target files before any
  write.
- Lossy replacement is a Manual judgement (analysis.md matrix group 5): the
  agent presents the diff evidence, asks the user, and records the intent in
  `Context`.

Rules:

- Every deploy requires user approval. The dry-run JSON is the plan artifact.
- Season replacement is the default. Whole-series replacement needs explicit
  approval.
- Require `verify_status == "passed"` before deploy.
- Prefer the Notion `TMDB ID` for target identity. If blank, use the single
  exact local NFO id. Normalized title + Jellyfin kind (release structure) +
  `季度` decide scope. Year is a tie-breaker only.
- Keep the generated backup until the user explicitly deletes it.

### Recovery and inspection

- `task deploy finalize --job <job.json> --candidate-root <p> --destination-root <p>`:
  after a crash, reports the deploy state (`intact`, `backed_up`, `promoted`,
  `promoted_pure_add`, `ambiguous`). The stage advances to `done` only when
  the state is `promoted`/`promoted_pure_add`, the stage is at least `verify`,
  and `verify_status == "passed"`. Anything else is report-only, exit 1.
  `promoted_pure_add` uses the job history entry `deploy_replace_pure_add` as
  its key for that destination — no history match means `ambiguous`, which is
  always agent-mediated.
- `diff <a_root> <b_root>`: read-only release comparison (path set + size +
  role). Verdict `duplicate`/`different_release`/`superset`/`subset`. No
  hashing. Never binds a job.
- `probe <file>` / `frames <file>`: ffprobe facts and fixed-position frame
  extraction. External binaries, optional. They feed the specials matching
  ladder (`analysis.md` §1.5) and the embedded-sub three-state label.
- `qbittorrent files <hash>`: per-file path/size/priority with a
  selected/total summary (partial-download detection, P3).

### Case matrix

Full torrent-content × existing-media judgement lives in `analysis.md`
(M01–M20). Summary:

| Case | Verdict |
|---|---|
| Single new media, target does not exist | `task deploy new` |
| Existing media, different release group | `task deploy replace` after explicit approval |
| Existing media, minor update or additional files | Manual (matrix group 5) — present diff, ask intent, record in `Context` |
| Season folder missing on target | Pure add via `deploy replace --scope season`  |
| Finished multi-episode collection | One staging root with per-file mapping |
| Active / on-air RSS | Blocked — wait for the collection to finish |
| One torrent with multiple TV seasons | Season-by-season replace, or series scope with explicit approval |
| One torrent with multiple movies or series | Split via `task split` (the CLI approves the plan), then one approved row per item. Each item runs the standard flow (M16/M17) |

## Next-step suggestions

`downloading` is the in-flight status: `task bind` ran and the torrent is
running. Start from these rows, then join each one to its qBittorrent state.
Propose one next step per row. Every suggestion waits for user approval
before any write. `todo` rows are not in flight: skip them unless the user
asks.

| Observed | Suggest |
|---|---|
| `downloading`, qBit complete | `task sync` (writes `downloaded` on evidence), then stage (§4 of SKILL.md) |
| `downloading`, qBit still downloading | Wait. Report progress only |
| `downloading`, qBit errored or torrent missing | `task sync` (writes `blocked` on evidence). Report the evidence |
| qBit complete, no `downloading` row matches | Propose `notion row-create` with the facts. Ask first |
| Multiple candidate matches | Ask the user which row or torrent to use |
| `downloaded`, staging present | Map episodes (SKILL.md Stages 4) |
| `organizing`, candidate organized | `task verify` (SKILL.md Stages 5) |
| `verifying`, verify passed | Deploy with approval (SKILL.md Stages 6) |
| `blocked` | Report the evidence. Ask what to do |
| `done` | Nothing to do. Offer optional manual scrape or Jellyfin steps |
