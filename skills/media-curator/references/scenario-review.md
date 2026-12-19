# 情境矩陣 review 記錄

State: 2026-12-19 · **已暫停：等用戶提供真實 example torrent 先繼續**（eval fixture；見 session note）。
規則：〔決定〕只限用戶明確拍板；其餘一律提案／開放。

## 1. 決定

| # | 情境 | 決定 |
|---|---|---|
| 1 | A1 電影 × 相同 release 已存在（S8 duplicate） | 重複判定＝三層全吻合：release tag／group ＋ 主影片相對路徑集合 ＋ 逐檔 byte size。全吻合 → skip（唔 deploy、唔郁 Notion、報告重複）。集合唔同 → 唔同 release → **M02**（電影同名 replace）／M06。多 extras → 超集 → M02 審批。歧義 → 停，附兩邊 inventory 對照問用戶。Notion `完成`／TMDB ID 係 context 唔係證據 |
| 2 | S7：為現有 show 加新一季（target 嗰季 folder 冇） | **修 CLI 語義**：`deploy replace --scope season` 時 destination 季 folder 唔存在 → 唔做 backup，直接 promote candidate 季 folder 入 target show，目的地必用零填充 `Season {n:02d}`（`_season_dir` fallback 唔補零嘅 trap，C2）。存在但空嘅 folder 同 backup+swap branch，顯式測試；dry-run 純新增時報 `backup=None`＋「新增，冇 backup」；candidate 多出嘅其他季 dry-run 要列出留在 organize_output_root；`_blocking_missing` 對不存在 destination 回空係意外正確 — 加顯式測試鎖住。同改自動修 A5 特別篇（`Season 00` 冇嘅情況）。Show-level 繼承按決定 #6 刪除。屬待辦代碼改動＋測試 |
| 3 | Flag 改名（rsync 命名法） | `--allow-partial-replacement` → **`--delete`**。語義＝rsync `--delete --backup`（後者喺契約無條件開：backup 永不自動剷）。**文檔／錯誤訊息必須寫明「--delete 唔剷任何嘢，只准 target 獨有檔案入 backup」**（headline invariant 係 backup 永不刪，個名易誤讀）。舊名唔留 alias。影響：CLI＋`replace.py`＋tests＋`deployment.md`＋矩陣 M07。**`deployment.md` 行 88 重寫同 flag 改名同 CLI 批次一齊出，唔單獨漂移**。屬待辦批次 |
| 4 | 組 5（M07/M11 有損失替換） | 冇通用規則可以寫（用戶結論：唔可能為所有人寫出通用指令）。判定改 **Manual**：agent 呈現 diff 證據 → 問用戶意圖 → 用戶意圖／決定經 `set-context` 記入 `Context` row（契約唯一容許嘅 machine state 位）。唔強制 `--delete` 流程化；唔逐項 gate 自動化。Folder swap 維持現狀（用戶確認：跨 group 換 release 慣用成個 folder 換，唔做 overlay）。之前嘅 identity-reconciliation gate 提案撤回，只可做唯讀 diff 呈現 |
| 5 | Partial torrent 嘅發現要記錄 | Agent 偵測到 torrent 係 partial 嘅嗰一刻（任何時點：matching／bind 前／stage 前）就要經 `set-context` 記入 `Context`：partial 事實（例如 selected/total 檔案數、偵測時點），唔只記用戶意圖答覆。發現→記錄→問意圖→意圖再記錄，全程入 `Context`。**注意 `set-context` 係全塊替換：每次寫都要帶累積塊（發現事實＋意圖），唔可以寫 delta，否則第二寫沖走第一寫** |
| 6 | Season scope 刪除 show-level 繼承（oracle M4；2026-12-20 用戶授權「do the best」由 agent 拍板） | `replace.py` season scope **刪除 `_inherit(target_root, candidate_root, show_level=True)`**：copy 入 candidate root 嘅 tvshow.nfo／artwork 永遠孤兒喺 organize_output_root（swap 只郁 season folder），backup rename fail 嗰陣污染 candidate；pure-add 模式下定義上冇用。Season 級繼承照舊 — 嗰個先有用。屬待辦代碼改動＋測試 |
| 7 | 座標軸統一（oracle M2；2026-12-20 用戶授權「do the best」由 agent 拍板） | A 軸標準化 **A1–A11**（A10＝partial 揀選下載、A11＝單一集），review／矩陣定義一次；T1–T7 保留做 A 軸嘅用戶語言別名；新增矩陣 M20（單集／部分季 → Manual，A10 家族）。遷移後移除舊 S 對照表 |

## 2. 提案（待用戶決定）

| # | 主題 | 提案內容 | 狀態 |
|---|---|---|---|
| P1 | CLI `diff` 指令 | `media-curator diff <a> <b>`，top-level、唯讀、唔綁 job。輸出 JSON：逐檔 path/size/role 對照＋verdict：`duplicate`／`different_release`／`superset`。tag 比較留 agent | 方向由用戶提出；細節未確認 |
| P2 | replace 審批分級 | 零損失→一次審批；全劇 scope→明確審批；身份歧義→停；`deploy new`→一次審批；自動 replace 冇審批→永遠唔做。~~有損失逐項列清＋明示接受~~ **有損失分支已被決定 #4 取代**（Manual＋問意圖） | 部分已吸收 |
| P3 | partial 偵測 | `qbittorrent files <hash>`（唯讀）：逐檔 `path/size/priority`，`0`=未揀。判定表：`progress<1`→未載完；`progress==1`+`completion_on>0`+有 priority 0→揀選下載；全 priority>0→完整。今日 CLI 冇 call `/torrents/files` | 未決 |
| P4 | partial 時 Notion row 點更新 | A10a（未載完）唔寫嘢，row 留 `下載中`（現契約）。A11（row 已 `完成`）唔寫嘢（現契約）。A10b 兩個選項：**A** sync 照寫 `下載完成`，partial 詳情入 `Context`（`set-context`，契約唯一位）；**B** sync 見 partial 唔寫 `下載完成`，row 留 `下載中`（qBit 角度失真＋sync 多一個 query） | 用戶留待後談 |
| P5 | A2 × 同季存在（S3–S5）呈現方式 | ~~CLI 行為唔變；missing_files 分類呈現~~ **已被決定 #4 取代**（Manual＋問意圖＋Context 記錄） | 已解決 |

## 3. 開放情境（未討論）

### A 軸 taxonomy v2（用戶實戰版，2026-12-18）

| # | Torrent 內容 | 對應矩陣 | 狀態 |
|---|---|---|---|
| T1 | 單一集（1 episode） | **缺口** — 矩陣未有；結構上係「入現有 show 嘅單集」或「未完季嘅第一集」，同 A10/組 5 家族重疊 | 未討論 |
| T2 | 完整一季 | M04–M08 | 已覆蓋 |
| T3 | 多季 | M09–M11 | 已覆蓋（A3 N-row 問題開放中） |
| T4 | 多季／單季＋電影混合 | **缺口** — 現 M18 混合 Blocked；但 anime bundle（劇＋劇場版）係常見 case，結構同 M16 collection import 同族 | 未討論 |
| T5 | 單一電影 | M01–M03 | 已覆蓋 |
| T6 | 多電影（續集，sequel） | M16 家族 | Collection import 提案中 |
| T7 | 多電影（無關，collection） | M16 | Collection import 提案中 |

### Anime 特別篇擺位（用戶實戰補充）

同一個 torrent／show 入面，特別篇擺位有三種形態，仲可以並存：

1. **專屬 folder**（Season 00／Specials）— 現有流程直接處理。
2. **季 folder 入面嘅 SP／special 子資料夾或命名** — 靠 episode mapping
   分類（season 0），低信心 mapping 要用戶審批（現有規則）。
3. **「混入」正片集數**（例如 `Show - 05.mkv` 實際係 SP）— 同上，
   mapping＋用戶審批解決；agent 唔得單靠檔名判斷。

結論：特別篇擺位唔需要新 CLI 能力，需要嘅係 agent 偵測三種形態＋
用戶審批 mapping；矩陣 A 軸要註明形態多變。

### 其餘開放

- A3 多季 × Notion N-row 結構問題（一 torrent 多 row trade-off，未決）
- A4 on-air RSS（M12）
- M16 collection import 提案（T6/T7）

## 實證發現（2026-12-20，14 個真實 torrent fixture）

通用結構指令已寫入 `references/torrent-structure.md`（編號 scheme 分類、
特集擺位 taxonomy、junk 判準、TMDB 模型陷阱、BDMV 處理）。
實證支持：agent 可以由 torrent 樹＋網上查證完成 metadata 識別；
TMM 手動調號可由 mapping＋NFO 任務取代。發現庫存錯誤：
藥師少女 Season 0 NFO 集體 off-by-24；結緣神兩套重複資料夾；
AoT [88-94] 放咗 EXTRA 而非 Season 0。

### 逐 torrent 待用戶拍板（結構研究範圍内）

| # | 項目 | 問題 |
|---|---|---|
| Q1 | 药屋 猫猫 [23]/[24] | 映射 S0E49/E50（第47/48話），定係其實係 USJ 特備（E47/48）？要驗 runtime |
| Q2 | AoT [88-90]/[91-94] | 映射 TMDB S0E36/37（官方模型），定係照庫内先例留 EXTRA？（結構層面：映射歸映射，擺位係後續 B 軸事） |
| Q3 | AoT Chimichara 逐日檔 | TMDB Chibi Theater 係 2–4 日一集，粒度唔同：併做一集定留 extras？ |
| Q4 | TenSura [48.5]/[65.5] | 推斷 S0E14/E15，要驗 nfo/内容確認 |
| Q5 | TenSura S0 缺口 | E02/E03/E16 唔在 torrent，接受缺口定係另搽源？ |
| Q6 | Guren no Kizuna | 結構上係獨立 movie（876792），確認唔當做 S0 特集 |
| Q7 | Churutto 歸屬 | 獨立 series（tv/117786 S1）定係母 show S0E8–19？TMDB 兩邊都有 listing，只可揀一邊 |
| Q8 | YuYuYu `[00]` 版本 | runtime 驗證：~24分→S0E7（2017 總集編）、~47分→S0E20（2021版） |
| Q9 | Washio 三部曲 vs S2E1–6 | 同一故事兩個 cut：入 movie、入 TV、定兩邊都入（會重複計數）？ |
| Q10 | IV 系列映像 | junk 定用户想收藏？（YuYuYu IV01-05、Washio IV 12.3GB） |

（B 軸相關 — 新海誠拆定掉、钢铁侠3 replace、天氣之子 remux、Violet skip —
**唔喺現階段範圍**，結構研究完成先處理）

## 4. 背景事實（非決定，影響多個情境）

- CLI 冇 checksum、冇 diff 指令；`deployment.md` 明寫 no copy checksum。
- `_blocking_missing` 對 target 季 folder **每個**檔案要求 candidate 覆蓋
  （除 `.nfo`/artwork 可繼承）→ 換 group 換季必觸發 `--allow-partial-replacement`。
- Organize 唔搬字幕（凍結政策）→ candidate 季 folder 永遠冇 target 字幕
  → S3 `missing_files` 必含字幕。
- `deploy replace --scope season` 要求 target 嗰季 folder 已存在
  （否則 backup rename fail）→ 為現有 show 加新季係 CLI gap（S7）；
  替代路徑：`deploy new` 以 season folder 做 candidate（未經實測）。
- qBit `progress` 按**已揀**檔案計；`progress == 1` 唔代表齊；
  priority 0（`/torrents/files`）先係真相。
- A10 用戶陳述：partial 通常係明知有更新版／檔案新增而故意揀部分；
  通用規則難寫俾所有人 → 偏向 Manual、個案拍板（未正式決定）。
- A11 gate 次序：matching（季感知，unmatched 報告唔開 row）→
  A10 gate → B 軸（檔案系統為準，row 只係 context）→ 審批。
- `完成` terminal 永不降級；sync 見 row `完成` 唔寫；
  row 係 context，B 軸睇 `library_root` 實況。
- 底線（永遠適用）：唔靜靜雞部分 replace；deploy 要 verify passed＋審批；
  損失列清；agent 永遠唔剷 torrent／backup。

## 5. 待辦（全部情境過完之後）

1. 矩陣 `scenario-matrix.md` 按全部決定改寫
2. CLI 改動（P1 `diff`、P3 `qbittorrent files`、其他已決項）
3. Docs sync（SKILL.md、deployment.md、workflow.md、scripts/README.md）
4. Commit（等用戶明示）
