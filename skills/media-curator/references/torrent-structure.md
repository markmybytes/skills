# Torrent 結構通用處理指令

由 15 個真實 curated torrent（2026-12 收集；14 個原有＋1 個 YuYuYu
franchise 包）實證得出。配套：矩陣
`scenario-matrix.md`（判定）、review 記錄 `scenario-review.md`（決策）。
本文件定義 **agent 點樣由 torrent 檔案樹識別 metadata**（集數／季／特集），
唔定義 deploy 判定。

## 0. 鐵律

1. **Release group tag 唔係身份**：所有 `[...]` 括號組（`[VCB-Studio]`、
   `[DMG&EMD&VCB-Studio]`、`[7³ACG]`）先剝掉先做識別。同一 torrent 唔同
   folder 可以由唔同 group 聯名（AoT 五個 folder 五種組合）。
2. **Folder 名嘅 season 唔等於 TMDB season**：`The Final Season` = TMDB S4；
   S4 folder 入面嘅 `[88-90]`/`[91-94]` 反而係 S0 特集。一切以 TMDB 對表。
3. **檔名編號先係事實，TMDB 係裁決**：編號 scheme 唔一致係常態，唔係異常。
4. **集數對表驗證**：folder 影片數 vs TMDB season 集數（25/12/22/28 = AoT
   S1–S4）對得上先算高信心；對唔上就要解釋（絕對編號／缺集／特集混入）。

## 1. 編號 scheme 分類（實證全集）

| Scheme | 例子 | 處理 |
|---|---|---|
| 顯式 `SxxExx` | Kamisama `S01E01` | 直接映射，高信心 |
| Root 純數字 `NN`／`- NN` | Hoshikuzu `[01]`、Saijo ` 01`、Shigatsu `- 01` | 無 season token：由 torrent 標題＋集數 vs TMDB S1 推斷季 |
| **絕對連續編號跨 folder** | AoT `[01]–[94]`、TenSura `[01]–[72]` | 唔好逐 folder 重置；建 absolute→(season,episode) 全局對表（AoT 1–25→S1、26–37→S2、38–59→S3、60–87→S4） |
| **分數編號 `NN.5`／`NN.9`** | TenSura `[24.9]`、`[36.5]` | 場間回顧／閒話特集 → TMDB S0，唔入主季 |
| 子資料夾重新由 01 開始 | 猫猫的呢喃 `[01]–[24]` | 要 offset：S2 minis ＝官方第25–48話 → S0E25–46＋E49–50（**跳過** USJ 特備 E47–48） |
| **章節 folder（franchise pack）** | YuYuYu `Washio Sumi`/`Yuusha`/`Dai Mankai` | 章節名↔TMDB season 名對表＋每 folder 集數驗證（6/6/12）→ 章節内純數字映射到 season 子範圍（Washio=S2E1–6、Yuusha=S2E7–12；一個 season 可跨兩個 folder） |
| OVA／OAD 具名檔 | Shigatsu `OVA - Moments`、Kyoukai `00 OVA`、AoT `OAD01(3.5)` | 對 TMDB S0 標題表；`(3.5)`／`(0.5A)` 係插入位置提示 |
| Release 自設 `[SPxx]` tag | Moozzi2 `[SP00]`、`[SP01]` | **類型桶**（menu/NCOP/NCED），唔係 TMDB 特集號，必須無視 |

## 2. 特集擺位 taxonomy（比 review v2 更精細，全部實證）

1. **專屬頂層 folder**：`OADs/`（AoT）、`OAD Series/`＋`Coleus no Yume/`
   （TenSura）、`SPs/`（VCB 通用）→ 映射 TMDB S0。
2. **季 folder 內分數檔**：`[24.5]` 一族 → S0（見上表）。
3. **Root 混入**：Kyoukai `00 OVA`、ep13（TMDB S0E1）；Shigatsu OVA。
4. **中文命名 mini-series folder**：`猫猫的呢喃` — folder 名唔係 show 名，
   入面檔案用羅馬字（`Maomao no Hitorigoto S2`）。
5. **電影單獨頂層 folder**：`Guren no Kizuna` → **獨立 TMDB movie 876792**，
   永遠唔係 S0。
6. **SPs 内藏整套獨立短篇系列**：Churutto `[01]–[12]` 喺 `Dai Mankai/SPs` —
   TMDB 獨立 series（tv/117786），母 show S0 亦有重複 listing（E8–19）。
   揀一邊，唔准兩邊都入；**junk prefilter 唔准一刀切 SPs**。
7. **`[00]` 回顧檔**：`Yuusha no Shou [00]` ＝ S1 總集編「ひだまり」→ S0E7
   （2021 年 47 分版 → S0E20，runtime 分）。集數 0 檔入特集排查，唔可以跳過。
8. **Movie pack 内嘅電影可以係 TV 集數嘅劇場剪輯**：YuYuYu 三部曲＝
   S2 E1–6 同一故事嘅另一 cut — 查内容重疊，避免同 TV 集數重複計數。

**Junk 判準（唔入集數表）**：NCOP／NCED／PV／CM／Menu／`Non Telop`／
Commentary／Making。裁決依據＝**TMDB S0 有冇收錄**：Hoshikuzu、Saijo、
Welsh & Shedar 嘅 TMDB S0 都係 404 → 呢啲 torrent 所有非主季影片一律 junk。
**陷阱**：TMDB 有時用唔同粒度收錄（AoT Chibi Theater 2–4 日併一集 vs
Chimichara 逐日一檔）→ 冇 1:1 映射，flag 俾用戶，唔好自動併。

## 3. TMDB 模型陷阱

- **絕對編號做單一 Season**：药屋 S2 唔係 TMDB Season 2（404）——標準模型
  係 S1 共 72 集，S2 廣播集＝S1E25–48。分季只存在於 episode group。
- **特集插隊**：S0 編號唔連續（USJ 特備插喺 E47–48；AoT Final Chapters =
  S0E36/37 喺 S4 之後）。
- **同 show 兩個 entry**：Hoshikuzu 2024 真人版（tv/252411）唔好撞正版
  （tv/217404）。
- **跨源收錄位置唔同**：TMDB 將 Washio TV 放 S2、三部曲放獨立 movie；
  TVDB 就將部曲放 Specials；Churutto 有雙 listing（獨立 series＋母 show
  S0）。**按標題＋日期對，唔按 season index 對；同一內容只入一處。**
- **junk token 詞表（實證）**：`Announcement`／`Game CM`／`Blu-ray CM`／
  `PV`／`NCOP`／`NCED`／`IV`／`MV`／`Web Preview`／`Transformation Sence`／
  `On Air Ver.`＝類型桶；大細唔係内容訊號（12.3GB 嘅 IV 都係 bonus）。
- 查證次序：TMDB season 頁 → Wikipedia 集數表 → 庫內 `tvshow.nfo` tmdbid
  （唯一可信嘅庫內欄位）。

## 4. 非標準內容結構（Blocked/Manual 家族）

| 結構 | 例子 | 處理 |
|---|---|---|
| **BDMV raw disc image** | 天氣之子 5 碟 729 檔 | 冇單一影片檔；Blocked — 要 MakeMKV remux 揀 main playlist（`.mpls`），之後先行正常 movie 流程 |
| **多版本同片** | Violet Evergarden 劇場版 1080p＋2160p DoVi＋2160p SDR | 用戶揀版本；DoVi 為主時 SDR 係 fallback |
| **導演 collection** | 新海誠 6 檔 5 片 | M16 — 拆；TMDB 冇 collection id 可綁 |
| **單集 torrent** | Welsh & Shedar `- 11` | 部分季：映射 S1E11，缺 1–10/12 → 組 5／A10 家族問題 |
| **碟內附字幕** | 药屋 `.scjp.ass`／`.tcjp.ass`、钢铁侠3 外掛 `.ass` | 字幕凍結政策：organize 唔搬，留 staging |

## 5. 特集 → S0EXX 匹配指令集

目的：將非主季影片（fractional／具名 OVA／OAD folder／mini-series）映射到
TMDB S0 集號。單一證據唔夠，按信號階梯行，每步要引證。

**信號階梯（優先次序）**：

1. **檔名顯式標題**（最強）：`OVA - Moments`、`00 OVA` → 直接對 TMDB S0
   標題（Moments = Shigatsu S0E01）。
2. **插入位置 token**：`X.5`／`X.9`／`(3.5)`／`(0.5A)`／`(16.5B)` →
   推斷廣播窗口（夾喺邊兩話之間）。例：TenSura `[24.9]` 喺 S1 終話 24 同
   S2 首話 25 之間 → 場間特別篇。
3. **廣播窗口對表**：由 TMDB season 頁／Wikipedia 放送表攞相鄰主集
   放送日 → 揾 S0 入面唯一放送日落喺窗口嘅 entry。日文 Wikipedia
   放送表嘅特集行（JP標題＋放送日）係樞軸：令檔名 token 同 TMDB
   S0 entry 接得上。
4. **JP標題 ↔ TMDB EN標題對照**：閑話「ヒナタ・サカグチ」＝ S0E07
   'Digression: Hinata Sakaguchi'。雙邊對照先算驗證，單邊唔算。
5. **Runtime 佐證**：ffprobe（本地檔）／wiki runtime 欄 — 分辨回顧篇
   （~24 min）同真特別篇；亦係拆「同名唔同内容」嘅工具。**fallback
   次序：TMDB episode 頁 runtime → JP-Wikipedia runtime → ffprobe
   （本地檔在場時）**。0-byte 合成 fixture 世界冇 runtime — 依賴 runtime
   嘅 eval 案一律標「預期歧義」，ambiguous 判定為正確答案。
6. **粒度衝突 → 唔自動匹配**：源檔逐日一檔但 TMDB 2–4 日併一集
   （AoT Chimichara vs Chibi Theater）→ flag 俾用戶揀，唔准自動併。

**信心評級規則**：

| 證據 | 信心 |
|---|---|
| 階梯 1 或「3＋4 雙邊對上」 | 高 |
| 淨係 3（窗口唯一）或 4（標題近譯） | 中 |
| 淨係 2（位置推斷）或窗口多過一個候選 | 低 → 唔寫入 mapping，列用戶問題 |

**不准做**：位置推斷單獨作準；自動併粒度唔一致嘅特集；信庫内 NFO 集數。

## 6. Agent 流程（取代 TMM 手動調號）

1. Decode torrent（`features/torrent`）→ 檔案樹。
2. 剝 group tags → 識別編號 scheme（§1 分類）。
3. 網上查證 TMDB（season 頁＋Wikipedia 集數表）→ 對表＋集數驗證。
4. 特集逐檔分類（§2 taxonomy＋junk 判準）。
5. 產出 episode-map（`tmdb_episode_id` 由 TMDB API／頁面補齊）＋信心評級。
6. 低信心／歧義項列清問用戶（下面 review 記錄 §Open 有現成清單）。
7. `task organize`＋`task nfo` 落盤 — TMM 手動調號呢步由 mapping＋NFO
   任務完全取代；TMM 保留做可選人手 scrape。

## 附錄：14 torrent 實證結果表

| Torrent | TMDB | 映射摘要 | 信心 |
|---|---|---|---|
| Kamisama Kiss S01 | tv/62741 | S1E1–13 | 高 |
| Hoshikuzu Telepath | tv/217404 | S1E1–12；SPs junk | 高 |
| Saijo no Osewa | tv/312849 | S1E1–12；Extra junk | 高 |
| 药屋 S2 | tv/220542 | 主線＝S1E25–48；minis＝S0E25–46＋E49–50 | 高／中 |
| Welsh & Shedar - 11 | tv/335788 | S1E11（部分季） | 高 |
| Shigatsu TV+OVA | tv/61663 | S1E1–22＋S0E1 Moments | 高 |
| AoT 全包 | tv/1429 | abs 1–94 → S1–S4；OAD→S0E7,13–19；88–94→S0E36–37 | 高 |
| TenSura 全包 | tv/82684 | abs 1–72 → S1–S3；分數/OAD/Coleus→S0；Guren→movie/876792 | 高／中 |
| Violet Evergarden 劇場版 | movie/533514 | 多版本（DoVi 主）；SPs junk | 高 |
| 新海誠 collection | 5×movie（見 §4） | 導演 collection；星之聲 TV/DVD 兩版本 | 高 |
| 钢铁侠3 | movie/68721 | 單片 4K HDR＋外掛 ass；檔名無年份，hash 名 torrent | 高 |
| 天氣之子 BDMV | movie/568160 | raw disc 5 碟 → remux 先 | 高 |
| YuYuYu franchise 全包 | tv/71493＋3 movie＋tv/117786 | 章節 folder→season 子範圍（一季跨兩 folder）；`[00]`→S0E7；Churutto→117786 S1；三部曲＝S2E1–6 另一 cut；139 檔中 55 叙事＋84 junk | 高 |
| Kyoukai no Kanata（Anaskali） | tv 待查 | S1 E1–12；`00 OVA`＋Idol Saiban #1–5 → S0（EXX 待查） | 中（用户 note 佐證，未深查） |
| Tasogare Otome（ANK-Raws） | tv 待查 | S1 E1–13（**E13＝隱形特集 S0E1，用户 note 佐證**）；CM/PV/Info/Creditless＝junk；Audio commentary flac＝junk sidecar | 中（用户 note 佐證，未深查） |

詳細逐檔映射表＋引證（TMDB/Wikipedia URL）存 session 研究記錄；低信心
項（药屋 23/24、TenSura 48.5/65.5、Chimichara 粒度）列 `scenario-review.md`
Open 區待用戶逐項拍板。

**範圍聲明：本文件只研究 torrent 結構。現有媒體庫（B 軸）對表係下一階段**，
另行處理。
