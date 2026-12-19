# 情境矩陣：torrent 內容 × 現有媒體

> **Review 進行中，暫停等真實 example torrent**（eval fixture）。決策記錄同
> 開放項目見 `references/scenario-review.md`；已決定項目已反映喺本文件。

判斷矩陣，用嚟決定一個 release 點樣行。路徑名以 `references/path-contract.md`
為準；狀態同 stage 規則以 `references/workflow.md` 為準；deploy 規則以
`references/deployment.md` 為準。Review 決策記錄喺
`references/scenario-review.md`。

引用慣例：矩陣每一行有 **M 編號**（M01–M19），詳解章節同一編號。
舊對話嘅 S 編號對照：S1→M01、S2→M04、S3→M06、S4→併入 M07、S5→M07、
S6→M10–M11、S7→M05/M14、S8→M03/M08。

## 軸線

- **A 軸 — torrent 內容**（organize 之前用 `inventory` 檢查 staging 得出）。
- **B 軸 — 同一 show/movie 喺 `library_root` 下有冇現有媒體**
  （deploy 規劃之前由 agent 檢查檔案系統得出）。

## 判定

- **Standard**：完整流程 `bind → stage → organize → nfo → verify → deploy new`。
- **Replace**：同一條流程，但用 `deploy replace`，必須用戶明確審批。
- **Manual**：流程照行，但個分岔需要用戶決定；冇一條直路 CLI 路徑 — 停低問。
- **Blocked**：喺 stage 或 organize 之前停低；只報告，除咗 `task sync`
  嘅證據寫入之外，唔郁 Notion 狀態。

檔案層面嘅阻擋永遠唔會寫 Notion `阻塞`；`阻塞` 只會由 qBittorrent 證據經
`task sync` 寫入。檔案層面嘅問題只向用戶報告，row 保留現時嘅判斷狀態。

## 矩陣（按情境本質分組）

M 編號固定唔重排；A 軸（torrent 內容）同行 B 軸（現有媒體）係行內資料。

### 組 1 — 全新收錄（library 冇同名嘢，零衝突）

| M | Torrent 內容 (A) | 現有媒體 (B) | 判定 |
|---|---|---|---|
| M01 | A1 單一電影 | 冇 | Standard |
| M04 | A2 一季完整 pack | show 冇 | Standard |
| M09 | A3 多季已完結 | 冇 | Standard（多季 mapping 先審批） |
| M13 | A5 只有特別篇 | show 冇 | Standard |

### 組 2 — 重複（相同 release 已存在，零動作）

| M | Torrent 內容 (A) | 現有媒體 (B) | 判定 |
|---|---|---|---|
| M03 | A1 單一電影 | 相同 release 已存在 | Skip — 報告重複 |
| M08 | A2 一季完整 pack | 相同一季已存在 | Skip — 報告重複 |

### 組 3 — 補缺（現有 show 缺嗰季／特別篇 folder，純新增）

| M | Torrent 內容 (A) | 現有媒體 (B) | 判定 |
|---|---|---|---|
| M05 | A2 一季完整 pack | show 存在，該季 folder 冇 | Replace — 純新增（決定 #2；**CLI 待辦**：現時執行會喺 backup rename fail） |
| M14 | A5 只有特別篇 | show 存在，`Season 00` 冇 | Replace — 純新增（決定 #2，同 M05） |

### 組 4 — 對等替換（candidate 覆蓋齊 target，零損失）

| M | Torrent 內容 (A) | 現有媒體 (B) | 判定 |
|---|---|---|---|
| M02 | A1 單一電影 | 同名 movie folder，唔同 release | Replace（明確審批） |
| M06 | A2 一季完整 pack | 同一季存在，完全重疊 | Replace（明確審批） |
| M10 | A3 多季已完結 | show 存在，torrent 覆蓋晒全部季 | Replace `scope series` 或逐季 loop（明確審批） |
| M15 | A5 只有特別篇 | show 存在，`Season 00` 存在 | Replace `--scope season --season 0`（明確審批） |

### 組 5 — 有損失替換（candidate 覆蓋唔齊，CLI 強制 `--delete`）

| M | Torrent 內容 (A) | 現有媒體 (B) | 判定 |
|---|---|---|---|
| M07 | A2 一季完整 pack | 同一季存在，candidate 缺 target 檔案 | Manual — 呈現 diff 證據＋問意圖；意圖記入 `Context`（決定 #4） |
| M11 | A3 多季已完結 | show 存在，target 有 torrent 冇嘅季 | Manual — 呈現證據＋問意圖；意圖記入 `Context`（決定 #4） |

### 組 6 — 內容結構封鎖（torrent 本身唔可收錄）

| M | Torrent 內容 (A) | 判定 |
|---|---|---|
| M12 | A4 on-air／未完結季 | Blocked — 等季完結 |
| M16 | A6 多電影 | Blocked — 用戶先拆 release |
| M18 | A8 電影＋劇集混合 | Blocked — 先拆 |
| M19 | A9 只有 extras／字幕，冇主影片 | Blocked — 唔係媒體 release |

### 組 7 — 需用戶拆解／個案判定（Manual）

| M | Torrent 內容 (A) | 判定 |
|---|---|---|
| M17 | A7 多劇集 collection | Manual — 用戶手動為每個 show 開 row（agent 永不自動開）；拆開或逐劇審批 |
| M20 | A11 單一集／部分季（任何 B） | Manual — A10 家族：問用戶意圖，意圖記入 `Context`（決定 #4/#5） |

## Agent 檢查（每次都做，deploy 規劃之前）

1. `inventory <staging_root>` → 將內容分類入 A1–A11（A10＝partial 揀選下載、
   A11＝單一集；T1–T7 係 A 軸嘅用戶語言別名）。
2. 讀 `library_root`（或 `--target-root` 候選）→ 分類 B 軸。
3. 一個 release 對應一個 Notion row；零個或者多個 match → 停
   （永遠唔會自動開 row）。
4. 任何 deploy 之前要 `verify_status == "passed"`（CLI 會強制）。

## Replace 審批

- 每次 deploy 都要用戶審批（dry-run JSON 就係 plan artifact）。
- 預設季級 scope；全劇 scope 要明確審批。
- `--delete`（舊名 `--allow-partial-replacement`，決定 #3 改名）要用戶
  明確接受 target 獨有嘅檔案會被掟入 backup。
- Backup 永遠唔會自動刪除。

## 詳解

### M01 · M04 · M09 · M13 — 全新收錄（`deploy new`）

- Entry：標準流程；movie 用 `organize movie`，series 用已審批 mapping 嘅
  `organize series`。
- 檢查：`destination_root` 必須唔存在；多季／特別篇嘅 mapping 先經用戶審批。
- 審批：deploy dry-run plan。
- 指令：`task verify series|movie`、`task deploy new`。
- Notion：標準狀態；stage 到 `done` 之後由 `task sync` 寫 `完成`。
- 失敗：destination 已存在 → 錯誤，stage 唔會前進；agent 重新檢查 B 軸。
- Done：deploy exit 0 → `task sync` → `完成`。

### M02 — 同名電影、唔同 release（`deploy replace`）

- Entry：標準流程；deploy 分岔。`target_root` = 現有 movie folder。
- 語義：scope `series` 做全 folder 互換（backup → promote）。
- 檢查：dry-run `missing_files` 必須係空（target 檔案全部喺 candidate，
  或者係可繼承 `.nfo`／artwork）；唔空 → 落 M07 規則。
- 審批：flow 同 M06/M07 家族 — dry-run plan → 一次過用戶決定；
  `missing_files` 空 → 一個 YES 完事。
- 指令：`task verify movie`、`task deploy replace --scope series`。
- 失敗／Done：同 M06。

### M03 · M08 — 重複／已部署

- 檢查（三層全吻合先算重複）：release tag／group ＋ 主影片相對路徑集合
  ＋ 逐檔 byte size（inventory 兩邊各一次）。
  - 檔名／tag 唔同 → 唔係重複 → M02/M06。
  - 集合唔同 → 唔同 release → M02/M06/M07。
  - 集合同＋多 extras → 超集 → M02/M06 審批。
  - 集合同＋size 全同 → 重複。
- 行動：唔 deploy、唔郁 Notion；報告重複，row 保持原狀（通常 `完成`）。
- 歧義 → 停，附兩邊 inventory 對照問用戶。Notion `完成`／TMDB ID 係
  context 唔係證據。

### M05 · M14 — 為現有 show 加新一季／特別篇 folder（決定 #2）

- 語義（CLI 已決定要修）：`deploy replace --scope season --season <n>` 喺
  destination 季 folder **唔存在**時 → 唔做 backup（冇嘢好 backup），
  直接 promote candidate 季 folder 入 target show。
  Folder 存在 → backup + swap。同一改動覆蓋 `Season 00`（M14）。
- Show-level 繼承照舊：`tvshow.nfo`／artwork 由 target 根 copy 過 candidate。
- 審批：dry-run 明示「呢季係新增，冇 backup」。
- 指令：`task verify series`、`task deploy replace --scope season --season <n>`。
- Done：deploy exit 0 → `task sync` → `完成`。
- （實作狀態：待辦，見 review 記錄決定 #2。）

### M06 — 同一季、唔同 release group（`deploy replace --scope season`）

- Entry：標準流程；deploy 分岔。
- 檢查：dry-run `missing_files` 必須係空（target 嘅集數／extras 全部
  喺 candidate 入面，或者係可繼承嘅 `.nfo`／artwork）；target 嘅
  `Season NN` folder 必須存在。
- 審批：replace 一次過審批；要講明 backup 後綴同損失（`missing_files`
  係空嘅話就冇損失）。
- 指令：`task deploy replace --scope season --season <n>`。
- Notion：標準狀態；檔案層面嘅阻擋唔會寫 `阻塞`。
- 失敗：`missing_files` 唔係空 → 落 M07。
- Done：deploy exit 0 → `task sync` → `完成`；報告 backup 路徑。

### M07 — candidate 缺 target 檔案（Manual，決定 #4）

- 冇通用規則。Agent 呈現 diff 證據（replaced／lost／gained 計數＋
  collateral 逐項）→ 問用戶意圖 → 意圖經 `set-context` 記入 `Context`。
- CLI `--delete`（決定 #3 改名）仍然存在做逃生門，但唔做流程化 gate：
  用唔用由用戶意圖答覆決定。
- Folder swap 維持現狀：跨 group 換 release 慣用成個 folder 換。
- Notion：用戶決定之前唔郁。Done／失敗：同 M06。

### M10 · M11 — 已完結多季 collection

- Entry：標準流程；一個 staging root，跨季逐檔 mapping。
- 檢查：mapping 乾淨（每個檔案都有無歧義 season／episode）；
  特別篇入 `Season 00`；organize 之前用戶審批多季 mapping。
- **M10** torrent 覆蓋晒 target 全部季：兩條 CLI 路徑 —
  - `deploy replace --scope series`：一次審批、全劇互換；
    `missing_files` 要係空（否則用戶要接受部分損失）。
  - 逐季 `deploy replace --scope season --season <n>`：N 次審批、
    每季獨立 `missing_files` 檢查，show 級中繼資料唔郁。
    逐季 loop 係較安全嘅預設：爆炸半徑細，其他季零風險。
- **M11** target 有 torrent 冇嘅季：Manual（決定 #4）— 呈現證據
  （例如全劇 swap 會將多出嘅季掟入 backup）→ 問用戶意圖：
  只逐季處理有覆蓋嘅季，定停。意圖記入 `Context`。
- 冇現有 show → M09。Done：同 M06。

### M12 · M16–M19 — Blocked

- M12 on-air：等季完結。
- M16 多電影／M18 混合：用戶先拆 release。
- M17 多劇集：用戶手動為每個 show 開 row（agent 永不自動開）；拆開或者逐劇審批。
- M19 冇主影片：唔係媒體 release。
- 共通：喺 stage／organize 之前停；只報告；唔郁 Notion 狀態
  （`阻塞` 只由 qBit 證據經 `task sync` 寫入）。

## Done 條件（所有有執行嘅情境）

Deploy exit 0 → job stage `done` → `task sync` 寫 `完成`
（終端狀態，永不降級）。報告 release 名、destination、集數範圍、
extras 數目、replace 結果同 backup 路徑。TMM scrape 同 Jellyfin scan
係 Done 之後嘅可選步驟，永不回退 `完成`。
