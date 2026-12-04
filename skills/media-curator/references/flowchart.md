# Media Curator 流程圖

## 參與者

| 參與者 | 責任 |
|---|---|
| 用戶 | 建立 todo row、揀 torrent、啟動 qBit、準備字幕、批准模糊 mapping 同替換、執行 TMM |
| Agent | 匹配 torrent 同 row、研究集數身份、要求批准、`Context` 更新、可選觸發 Jellyfin scan |
| `media-curator` CLI | 確定性 qBit export、staging、task sync 狀態、檔案放置、NFO、字幕、驗證、deploy new／replace |
| qBittorrent | 下載同做種狀態 |
| Notion | 意圖、狀態、Context、`.torrent` 附件 |
| tinyMediaManager | 可選手動 metadata／artwork enrichment |
| Jellyfin | 可選 library scan 同播放驗證 |

## 完整流程

```mermaid
flowchart TD
    E0[入口：已有 Notion todo rows] --> W0[等待用戶加 qBit torrent]
    W0 -->|已加 torrent| M[匹配 qBit torrent 同 Notion row]

    E1[入口：qbittorrent list 或 process completed torrents] --> M
    M --> MC{只有一個高信心匹配？}
    MC -->|沒有匹配| IG[忽略無關 torrent]
    MC -->|多個匹配| AM[要求用戶選擇 row]
    AM --> M
    MC -->|一個匹配| EX[從 qBit export .torrent]

    EX --> AT[將 .torrent attach 到 Notion]
    AT --> CP[CLI task bind 建立 campaign.json]
    CP --> DL[Notion：下載中]
    DL --> QC{qBit 已完成？}

    QC -->|未完成| WD[等待；保持 下載中]
    QC -->|錯誤或缺少檔案| BD[Notion：阻塞]
    QC -->|已完成| DC[Notion：下載完成]

    DC --> ST[Stage：copy qBit content 去 media staging]
    E2[入口：檔案已 staging] --> ST
    ST -->|Copy 失敗| BS[Notion：阻塞]
    ST -->|成功| SS[Notion：待字幕]

    SS -->|字幕已準備或不需要字幕| INV[Inventory staging]
    E3[入口：organize request] --> INV
    INV --> MAP[Agent 建立 episode-map.json 或電影計劃]
    MAP --> MA{需要批准？}

    MA -->|需要| AP[用戶批准 mapping]
    AP --> MAP
    MA -->|不需要| TY{媒體類型？}

    TY -->|劇集| NFO[生成 episode NFO]
    NFO --> ORG[整理劇集 candidate]
    ORG -->|衝突| BC[Notion：阻塞]
    ORG --> SUB[放置 staging 字幕]
    SUB -->|有未配對字幕| BSUB[Notion：阻塞]
    SUB -->|成功| VER[驗證劇集 candidate]

    TY -->|電影| MOV[整理電影 candidate]
    MOV -->|衝突| BC
    MOV -->|有未配對字幕| BSUB
    MOV -->|成功| VMOV[驗證電影 candidate]

    E4[入口：verify request] --> VER
    E4 --> VMOV
    VER -->|失敗| BV[Notion：阻塞]
    VMOV -->|失敗| BV
    VER -->|通過| EXIST{Library 已有 folder？}
    VMOV -->|通過| EXIST

    EXIST -->|新劇集或電影| PROM[將 candidate promote 入 library]
    E5[入口：promote request] --> PROM
    PROM -->|Rename 失敗| BP[Notion：阻塞]
    PROM -->|成功| DONE

    EXIST -->|已有劇集| REP[準備 replacement]
    E6[入口：replace request] --> REP
    REP -->|範圍或目標不清楚| AR[要求用戶批准 replacement]
    AR --> REP
    REP -->|Rename 失敗| BR[Notion：阻塞；可行時 rollback]
    REP -->|成功| DONE

    E7[入口：candidate 已驗證或 done request] --> DONE
    DONE --> POST{Done 後可選工作？}
    POST -->|沒有| END[出口：完成]
    POST -->|TMM| TMM[用戶手動執行 TMM]
    TMM --> JF[可選 Jellyfin scan]
    POST -->|只做 Jellyfin| JF
    JF --> END
```

## 所有入口

| 入口 | 觸發方式 | 必要證據 | 第一個動作 |
|---|---|---|---|
| `target` | 用戶建立或查看 todo row | Notion row 存在 | 等 torrent；不操作 qBit |
| `download` | 用戶已加 qBit torrent 或要求同步 | qBit URL／auth config；Notion row candidates | 匹配 torrent 同單一 row；`task bind` |
| `process-completed` | 用戶要求處理所有已完成 torrent | qBit list；Notion rows | 一次處理一支已完成 torrent |
| `stage` | qBit torrent 已完成 | 完整 qBit state；qBit→本機 path mapping | Copy 去 media staging |
| `organize` | 檔案已搬到 media staging | Staging root；字幕或 `no subtitles`；mapping | Inventory 後整理 |
| `verify` | Candidate 已存在 | Candidate root；mapping 或電影 folder name | 執行本地驗證 |
| `promote` | 新劇集／電影 candidate 已通過驗證 | Candidate path；不存在嘅 destination | Rename candidate 入 library |
| `replace` | 已有劇集 candidate 已通過驗證 | Target show；scope；用戶批准 | 繼承、backup、swap |
| `done` | Candidate 已驗證並放入 library | Verify report；最終路徑 | `task sync` 應用 `完成` |
| `post-done` | 用戶要做 metadata 或 library scan | TMM 確認或 Jellyfin config | 執行可選手動／自動步驟 |

## 所有出口

| 出口 | 意思 | Notion 狀態 | 恢復動作 |
|---|---|---|---|
| `WAIT_TORRENT` | Todo 存在但未揀 torrent | `待決定` 或 `待下載` | 用戶加 torrent 入 qBit |
| `IGNORE_UNRELATED` | qBit torrent 沒有匹配 tracked row | 不變 | 不需要 |
| `WAIT_MATCH` | 多個 Notion rows 匹配 | 不變 | 用戶選擇 row |
| `WAIT_DOWNLOAD` | qBit torrent 未完成 | `下載中` | 完成後重跑 `stage` |
| `BLOCK_DOWNLOAD` | qBit error、missing files 或未知狀態 | `阻塞` | 用戶修復 qBit |
| `WAIT_SUBTITLES` | Staging 完成；字幕未準備 | `待字幕` | 用戶加字幕或宣告不需要 |
| `WAIT_MAPPING` | 集數身份需要批准 | `待配對` | 用戶批准 mapping |
| `BLOCK_CONFLICT` | Destination 或 basename 衝突 | `阻塞` | 用戶解決衝突 |
| `BLOCK_SUBTITLE` | 已提供字幕無法配對 | `阻塞` | 用戶修正字幕輸入 |
| `BLOCK_VERIFY` | Candidate video／NFO 驗證失敗 | `阻塞` | 重跑 organize 或修正 mapping |
| `WAIT_REPLACE` | Replacement scope／target 未批准 | `驗證中` | 用戶批准 replacement |
| `BLOCK_RENAME` | Promote／replace rename 失敗 | `阻塞` | 需要時 restore backup；重試 |
| `DONE` | 檔案整理完成 | `完成` | 可選 TMM／Jellyfin |
| `POST_DONE` | TMM／Jellyfin 已完成 | `完成` | 不需要 |

## 各階段契約

| 階段 | Handler | 前置條件 | 動作 | 輸出 | 成功狀態 | 失敗狀態 |
|---|---|---|---|---|---|---|
| Match | Agent + CLI + Notion MCP | qBit auth config；Notion rows | 正規化 title／season；要求唯一匹配 | `.torrent`；page ID；qBit hash | `下載中` | `阻塞` 或問用戶 |
| Bind | CLI | 單一匹配；qBit hash；path mapping | `task bind` 建立 campaign | `campaign.json` | 不變 | `阻塞` |
| Download | qBittorrent | Torrent 已加入 | 下載同做種 | 完整 content path | `下載完成` | `下載中` 或 `阻塞` |
| Stage | CLI | qBit 完整；已映射 source path | Plain copy 去 staging | Staged tree | `待字幕` | `阻塞` |
| Subtitle input | 用戶 | Staging 存在 | 放 `<staging>/subs/` 或宣告不需要 | 字幕集合 | `待配對` | `待字幕` |
| Mapping | Agent + 用戶 | Inventory；provider／wiki access | 建立並批准 episode map | `episode-map.json`；ambiguity report | `整理中` | `待配對` |
| NFO | CLI | 已批准 episode map | 寫 `<video basename>.nfo` | Episode NFO | `整理中` | `阻塞` |
| Series organize | CLI | Staging；mapping；candidate root | Move 影片；歸檔 extras | 劇集 candidate | `整理中` | `阻塞` |
| Movie organize | CLI | 一部電影 video；folder name | Move video／artwork／字幕／extras | 電影 candidate | `整理中` | `阻塞` |
| Series subtitles | CLI | 已整理劇集 candidate；staging 內字幕檔 | 配對、正規化、放置 | 字幕報告 | `整理中` | `阻塞` |
| Series verify | CLI | 劇集 candidate；mapping | 檢查影片路徑同 NFO 數值 | Verify report | `驗證中` | `阻塞` |
| Movie verify | CLI | 電影 candidate；folder name | 檢查唯一頂層影片 | Verify report | `驗證中` | `阻塞` |
| Promote | CLI | 新 candidate；destination 不存在 | Rename candidate 入 library | 最終 library path | `完成` | `阻塞` |
| Replace | Agent + 用戶 + CLI | 已有劇集；已批准 scope | 繼承、backup、swap、失敗時 rollback | 最終路徑；backup | `完成` | `阻塞` |
| Done | CLI `task sync` + Agent MCP | Verify 同放置證據 | MCP 更新 Context；sync 套用 evidence 狀態 | Notion `完成` | `完成` | `阻塞` |
| TMM | 用戶 | 可選 metadata 工作 | 手動 scrape | 用戶確認 | `完成` | 可選備註 |
| Jellyfin | Agent 或 用戶 | 可選 scan | Refresh 同檢查 library | 播放證據 | `完成` | 可選備註 |

## 判斷條件

### qBit 完成條件

必須全部成立：

```text
progress == 1
completion_on > 0
state in {uploading, stalledUP, forcedUP, queuedUP, pausedUP, stoppedUP}
```

拒絕 `error`、`missingFiles`、`unknown`、`moving`、`checking*`、
`downloading` 同所有其他狀態。

### Torrent 匹配

- 正規化 torrent title 同 season。
- 對照 Notion `名稱` 同 `季度`。
- 只有一個高信心匹配先自動關聯。
- 零匹配時忽略；除非用戶明確指定某個 row。
- 多個 row 匹配時問用戶。

### 字幕政策

- Staging 內字幕檔；`<staging>/subs/` 優先。
- 不自動搜字幕。
- `no subtitles` 是有效明確輸入。
- 任何已提供但未配對字幕都會阻塞完成。
- 已知語言碼正規化為 `zh-CN`、`zh-Hant`、`en` 或 `ja`。
- 未知 token 保持不變。

### Mapping 批准

以下必須由用戶批准：

- Season 00 specials。
- Absolute→aired 轉換。
- Multi-episode 檔案。
- Provider 集數次序衝突。
- 低信心身份。

### 劇集整理

- 保留原影片 filename。
- 使用 `Season NN/`；specials 使用 `Season 00/`。
- Episode NFO basename 必須同影片 basename 相同。
- Artwork 留喺劇集根目錄。
- 既有 episode NFO 留喺匹配影片旁邊。
- 其他非主檔全部放入 `EXTRA/`。
- `subs/` 不進入 extras 歸檔。

### 電影整理

- 來源必須只有一部影片。
- 保留用戶提供嘅 folder name 同影片 filename。
- 拒絕不安全或 Windows reserved folder name。
- 不生成 `movie.nfo`。
- Artwork 留喺電影根目錄。
- 字幕由 `task subtitles movie` 放置；`task organize movie --no-subs` 唔放置。
- 其他檔案放入 `EXTRA/`。

### Promote 同 Replace

- 新項目：destination 必須不存在。
- 已有項目：優先 Notion `TMDB ID`；若空白，用單一 exact media NFO 嘅 show/movie ID；normalized title + `類型` + `季度` 判斷 scope，year 只作 tie-breaker。
- 預設 replacement scope 係單一 season。
- Whole-series replacement 必須明確批准。
- 繼承缺少嘅 `tvshow.nfo`、`season.nfo`、相同相對路徑嘅 episode NFO
  同 artwork。
- 舊 target rename 做 `.backup-YYYYMMDD-HHMMSS`。
- 永不自動刪除 backup。
- Backup 後 promote rename 失敗時，嘗試 rollback。

### TMDB ID matching

- Notion `TMDB ID` 係 show/movie 級；劇集多個季度分享同一個 show ID。
- 按 Notion 階段選 source：
  - `待決定`／`待下載`／`下載中`／`下載完成`／`待字幕`／`待配對`：未有 library NFO，用 provider research（TMDB/TVDB/AniList）；唔好假設 media 檔案存在。
  - `整理中`／`驗證中`／`完成`／replace：可以用 local `tvshow.nfo`／`movie.nfo` 嘅 `<tmdbid>` 作 verify 或填寫。
- `發佈年份` 呢一行嘅發佈年；TV NFO year 係 show 年。Year 唔同唔可以單獨否決 exact title match。
- 永遠唔好用 episode NFO 嘅 `<uniqueid type="tmdb">` 做 Notion `TMDB ID`。
- Exact title + `類型` 匹配 + 唯一 candidate -> 接受，即使 year mismatch。
- 多個 candidate 有唔同 TMDB ID -> review；唔准靠 title 相似度亂猜。
- 已有 `TMDB ID` 永不 overwrite。

### Done 條件

必須全部成立：

```text
Candidate 已整理
+ 字幕階段完成或明確 no subtitles
+ 本地驗證通過
+ Candidate 已 promote 或 replacement 已完成
+ Notion Context 已更新
```

TMM 同 Jellyfin 係 optional post-`Done` 步驟。

## 產物

```text
<media root>/.media-curator/campaigns/<campaign-id>/
├─ campaign.json
├─ episode-map.json
├─ inventory.json
├─ plan.json
├─ events.jsonl
└─ reports/
   ├─ ambiguity.json
   ├─ subtitles.json
   ├─ verify.json
   └─ replacement.json
```

## 安全不變條件

- 一次只處理一支 release。
- 修改前先 dry-run。
- 永不覆蓋 destination conflict。
- 永不刪除 torrent、source media 或 backup。
- 拒絕 path traversal 同不安全 folder name。
- 拒絕 staging symlink。
- 阻止重複 destination basename。
- TMM 保持 manual。
- 憑證不得進入 Notion、campaign 或 log。
