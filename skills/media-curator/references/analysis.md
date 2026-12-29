# 情境分析：結構識別 × 判定矩陣

Agent 判斷知識嘅唯一來源，兩部分一條鏈：**Part 1** 由 torrent 檔案樹識別
metadata（集數／季／特集），**Part 2** 按識別結果查判定矩陣決定點樣行。
數據形狀（路徑／job／episode-map／命名）見 `formats.md`；流程行為（狀態／
服務／deploy 語義）見 `workflow.md`。

引用慣例：矩陣每一行有 **M 編號**（M01–M20）。A 軸標準化 A1–A11
（A10＝partial 揀選下載、A11＝單一集）；T1–T7 係 A 軸嘅用戶語言別名。

**Contents**

- 1.0 鐵律
- 1.1 編號 scheme 分類（實證全集）
- 1.2 特集擺位 taxonomy（全部實證）
- 1.3 TMDB 模型陷阱
- 1.4 非標準內容結構（Blocked/Manual 家族）
- 1.5 特集 → S0EXX 匹配指令集
- 1.6 Agent 流程（取代手動調號）
- 1.7 16 torrent 實證結果表
- 2.1 軸線
- 2.2 判定
- 2.3 矩陣（按情境本質分組）
- 2.4 Agent 檢查（每次都做，deploy 規劃之前）
- 2.5 Replace 審批
- 2.6 詳解
- 2.7 Done 條件（所有有執行嘅情境）

---

# Part 1 — Torrent 結構識別指令

由 16 個真實 curated torrent（2026-12 收集；14 個原有＋1 個 YuYuYu
franchise 包＋1 個 Carnival Phantasm SP0X 案例）實證得出。本部分定義 **agent 點樣由 torrent 檔案樹識別
metadata**，唔定義 deploy 判定。

## 1.0 鐵律

1. **Release group tag 唔係身份**：所有 `[...]` 括號組（`[VCB-Studio]`、
   `[DMG&EMD&VCB-Studio]`、`[7³ACG]`）先剝掉先做識別。同一 torrent 唔同
   folder 可以由唔同 group 聯名（AoT 五個 folder 五種組合）。
2. **Folder 名嘅 season 唔等於 TMDB season**：`The Final Season` = TMDB S4；
   S4 folder 入面嘅 `[88-90]`/`[91-94]` 反而係 S0 特集。一切以 TMDB 對表。
3. **檔名編號先係事實，TMDB 係裁決**：編號 scheme 唔一致係常態，唔係異常。
4. **集數對表驗證（範圍限定）**：folder 影片數 vs TMDB season 集數
   對得上先算高信心；對唔上 agent 內部要解釋到（絕對編號／特集混入），
   但**唔對用戶報缺**：模型有 pack 冇＝release group 取捨，無從判斷意圖
   ；可見性由 mapping 審批嘅中性覆蓋摘要承擔. 對表只喺
   torrent 自我宣稱嘅覆蓋範圍內做（A 軸分類得出）；單季 pack 唔會因缺席
   嘅其他季誤報。

## 1.1 編號 scheme 分類（實證全集）

| Scheme | 例子 | 處理 |
|---|---|---|
| 顯式 `SxxExx` | Kamisama `S01E01` | 直接映射，高信心 |
| Root 純數字 `NN`／`- NN` | Hoshikuzu `[01]`、Saijo ` 01`、Shigatsu `- 01` | 無 season token：由 torrent 標題＋集數 vs TMDB S1 推斷季 |
| **絕對連續編號跨 folder** | AoT `[01]–[94]`、TenSura `[01]–[72]` | 唔好逐 folder 重置；建 absolute→(season,episode) 全局對表（AoT 1–25→S1、26–37→S2、38–59→S3、60–87→S4） |
| **分數編號 `NN.5`／`NN.9`** | TenSura `[24.9]`、`[36.5]` | 場間回顧／閑話特集 → TMDB S0，唔入主季 |
| 子資料夾重新由 01 開始 | 猫猫的呢喃 `[01]–[24]` | 要 offset：S2 minis ＝官方第25–48話 → S0E25–46＋E49–50（**跳過** USJ 特備 E47–48） |
| **章節 folder（franchise pack）** | YuYuYu `Washio Sumi`/`Yuusha`/`Dai Mankai` | 章節名↔TMDB season 名對表＋每 folder 集數驗證（6/6/12）→ 章節内純數字映射到 season 子範圍（Washio=S2E1–6、Yuusha=S2E7–12；一個 season 可跨兩個 folder） |
| OVA／OAD 具名檔 | Shigatsu `OVA - Moments`、Kyoukai `00 OVA`、AoT `OAD01(3.5)` | 對 TMDB S0 標題表；`(3.5)`／`(0.5A)` 係插入位置提示 |
| Release 自設 `[SPxx]` tag | Moozzi2 `[SP00]–[SP04]`；VCB Carnival Phantasm `SPs/[SP01]–[SP03]` | **標籤本身零語義，永遠禁止 SPxx→S0Exx**。兩家族語義見 §1.1.1 |
| **`[SPxx-N]` 多 part 特集** | VCB Bakuon!! `SP01-1`（census 實證） | 一集拆兩檔：episode_end 或兩 entry；粒度衝突 flag |
| **`EpNN`／`ENN` 前綴** | Exiled-Destiny `_Ep09_Subbed`、OZC `E01`（census 供給面 20k 檔，史上最大 scheme） | 同 bare NN 同規則：由標題推季，Ep 後數字＝集 |
| **`E NN(.5)` 插集** | OZC tokusatsu `E01.5 'What's in the name'`（BD box 常規插集） | .5 ＝場間特集 → S0 候選；對 TMDB S0 標題表 |
| **`#NNN` hash 編號** | AI-Raws `#078`（census 270 檔） | 同 absolute 連續編號規則 |
| **`第N話` CJK 編號** | Snow-Raws `第11話`、`第 05 話`（帶空格）、`第02話(`（無空格）（用戶庫 752 檔；供給面 DMG packs 亦有） | regex `第\s*(\d{1,3})\s*[話话集]`；同 bare NN 推季規則 |
| **場景式 SxxEyy 絕對集數** | Conan `S01E1284`、Fanren `S05E205`（census 實證） | **E>200 一律 flag 逐項審**，唔好直接映射 |
| **`- NN (季度重置)`** | Snow-Raws 每季重置 `第02話`（俺妹 S2） | 同 bare NN：標題＋folder 推季 |

### 1.1.1 `[SPxx]` 兩家族語義（2026-12-21 兩個 curated torrent 實證）

SP 號碼永遠唔係 TMDB 特集號，禁止直接映射 S0Exx。兩個實證家族：

| 家族 | 實證 | 結構 | 處理 |
|---|---|---|---|
| ① `[SPxx]`＋descriptor token | Moozzi2 四月謊言：`[SP00]`＝Menu/Tokuten、`[SP01]`＝NCOP、`[SP02]`＝NCED、`[SP03]`＝Bonus CD、`[SP04]`＝BD Scans | SP 號碼＝group 自訂**特典類別**序號；身份訊號喺 descriptor（Menu/NCOP/NCED/CD/Scan） | descriptor 落 junk 詞表判，成組 junk；真正特集（OVA - Moments→S0E1）反而冇 SP tag |
| ② `[SPxx]` 冇 descriptor | VCB Carnival Phantasm：`SPs/[SP01]`342MB、`[SP02]`293MB、`[SP03]`111MB，檔名除 SP 號碼外零線索 | SP 號碼＝group 對**未命名特典內容**嘅排序，真偽混合 | 逐檔入 §1.2 三分類程序；同 folder 嘅 junk（CM/Menu/NCOP/NCED/PV）照 token 判 |

Carnival Phantasm（tv/43295）外部證據：ACGRip 字幕組只翻 SP01/SP03（有敘事內容），SP02 屬解說劇情冇新畫面. TMDB S0 六條 entry（E1 Ilya's Castle／E2 EX Season／E3 EX 秋葉／E4 Fate/Prototype／E5 HibiChika／E6 Ep5 Commentary）. Tenrai remux 指證 VCB 嘅 Ilya's Castle split 兩 part. → SP 三檔身份要用 §1.5 信號階梯逐項釘. 粒度衝突（Ilya's Castle split／`[Special Season]`＝コハエース＋ひびちか＋デート編三段合併）一律唔自動併，flag 俾用戶。

## 1.2 特集擺位 taxonomy（全部實證）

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
9. **`[SPxx]` 無 descriptor 真偽混合**：Carnival Phantasm `SPs/[SP01]–[SP03]` —
   同 folder 嘅 CM/Menu/NCOP/PV 靠 token 判 junk；SPxx 三檔冇任何 token，
   SP01/SP03 有敘事內容、SP02 係 commentary 型 → 逐檔三分類，junk
   prefilter 唔准一刀切 SPxx（§1.1.1 家族②）。

**Junk 判準（唔入集數表）**：NCOP／NCED／PV／CM／Menu／`Non Telop`／
Commentary／Making. live census 2026-12-21 追加：Bonus／Creditless／
Image／Karaoke／Next／Preview／Spot／Trailer／Yokoku／未収録.
library census 同日追加：**IV**（訪談影片，動畫庫 87+79+55 個）／Teaser／
MV／DigestNN／DramaNN／`MenuNN_N` 子序號／`EPxx_NCED` 合體 token. 裁決依據＝
**TMDB S0 有冇收錄**：Hoshikuzu、Saijo、
Welsh & Shedar 嘅 TMDB S0 都係 404 → 呢啲 torrent 所有非主季影片一律 junk.
**陷阱**：粒度唔齊時唔好自動併 — 實證：VCB 呢啲 pack 已經逐 BD release
打包（AoT Chimichara Theater 9 檔＝TMDB S0 chibi 9 集，S3/TFS 批同），
同 TMDB 集數 1:1，唔需要併. 真衝突只出現喺源頭打包方式同 catalog 唔同
嘅情形 → flag 俾用戶，唔好自動併。

### 特集内容身份三分類（通用程序，2026-12-21 用戶要求）

特集資料夾（`SPs`／`Specials`／`OADs`／`[SPxx]`／root 零散檔）入面嘅每一個
非 junk 項目，都要做身份判別，**唔得靠 folder 名就塞入 `Season 00`** —
SPs 入面可以有電影、有獨立短篇系列、有母 show 特集，三種都實證過。

1. **TMDB 三方對表**：呢個内容喺母 show S0 有 listing？定係有自己嘅
   TV id？定係有 movie id？三個都查，唔當 S0 係預設答案。
2. **Runtime 分級（佐證）**：2–5 分 → webisode／mini（母 show S0 居多）；
   ~24 分 → 特別篇／回顧（S0 或 standalone）；45 分＋ → feature length，
   傾向 movie entry。
3. **雙 listing 陷阱**：同一内容 TMDB 兩邊都有 listing（例：Churutto＝
   tv/117786 S1＋母 show S0E8–19；药屋 USJ ONA 有自己 MAL id 但 TMDB
   只入 S0）→ 揀一處，永不兩處都入。
4. **用户既定偏好**：有自己系列身份嘅短篇（Churutto 型）→
   standalone series；SPs 入面嘅電影（長片）→ movie entry，唔入
   `Season 00`。
5. **庫內 NFO 只做交叉核對**：唔係答案來源；model answer 一定由外部
   來源（TMDB season 頁／放送表）推導。庫 NFO 同外部結論相符先算驗證。
6. 三方證據衝突或唔齊 → 停，問用戶。

## 1.3 TMDB 模型陷阱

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
  `On Air Ver.`＝分類桶；大細唔係内容訊號（12.3GB 嘅 IV 都係 bonus）。
- 查證次序：TMDB season 頁 → Wikipedia 集數表 → 庫內 `tvshow.nfo` tmdbid
  （唯一可信嘅庫內欄位）。

## 1.4 非標準內容結構（Blocked/Manual 家族）

| 結構 | 例子 | 處理 |
|---|---|---|
| **BDMV raw disc image** | 天氣之子 5 碟 729 檔 | 冇單一影片檔；Blocked — 要 MakeMKV remux 揀 main playlist（`.mpls`），之後先行正常 movie 流程 |
| **多版本同片** | Violet Evergarden 劇場版 1080p＋2160p DoVi＋2160p SDR | 用戶揀版本；DoVi 為主時 SDR 係 fallback |
| **導演 collection** | 新海誠 6 檔 5 片 | M16 — 拆；TMDB 冇 collection id 可綁 |
| **單集 torrent** | Welsh & Shedar `- 11` | 部分季：映射 S1E11，缺 1–10/12 → M20／A10 家族 |
| **碟內附字幕** | 药屋 `.scjp.ass`／`.tcjp.ass`、钢铁侠3 外掛 `.ass` | 字幕随 organize 搬到對應影片旁；embedded soft subs 計入「有字幕」判斷 |

## 1.5 特集 → S0EXX 匹配指令集

目的：將非主季影片（fractional／具名 OVA／OAD folder／mini-series）映射到
TMDB S0 集號。單一證據唔夠，按信號階梯行，每步要引證。

**offset 映射兩條硬前提（2026-12-22，iteration-2 eval 教訓）**：

1. offset 集數（mini-series → S0E25+ 之类）必須有 TMDB 母 show S0 listing
   直接證實嗰組集號先准映射。冇 listing＝集號係虛構 → 唔入 map，
   flag 等用户／等 TMDB 證據。
2. 映射前先證明 mini-series 屬於母 show（TMDB 母 S0 有 listing 或官方
   來源講明）. 證明唔到係另一套 show → 完全唔入呢個 map——
   episode-map 一個檔＝一個 series，跨 show 檔案係另一 release 嘅事
   （task split／獨立 Notion row）。羊的呢喃 案：同 release group
   唔等於同一 show。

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
5. **內容幀對照（D17，2026-12-21 拍板）**：CLI `probe`＋`frames`
   抽定點幀＋runtime／embedded-sub 事實 → agent 對 TMDB
   episode still／幀內 title card 做視覺對照. 幀≈某正集畫面＝commentary
   型證據（如 Carnival Phantasm SP02）；幀≈特集 still＝身份命中. ffprobe/
   ffmpeg 係外部 binary，冇裝就照三態政策退化（filename tag／uninferable）.
   TMDB 冇 still → 階梯自動降到下一級. 0-byte fixture 冇幀 — 依賴幀嘅
   eval 案標「預期歧義」。
6. **Runtime 佐證**：分辨回顧篇（~24 min）同真特別篇；亦係拆「同名唔同
   内容」嘅工具。**fallback 次序：TMDB episode 頁 runtime →
   JP-Wikipedia runtime → probe（本地檔在場時）**。0-byte 合成 fixture
   世界冇 runtime — 依賴 runtime 嘅 eval 案一律標「預期歧義」，ambiguous
   判定為正確答案。
7. **粒度衝突 → 唔自動匹配**：源檔逐日一檔但 TMDB 2–4 日併一集
   （AoT Chimichara vs Chibi Theater）→ flag 俾用戶揀，唔准自動併。

**信心評級規則**：

| 證據 | 信心 |
|---|---|
| 階梯 1 或「3＋4 雙邊對上」 | 高 |
| 階梯 5 幀對照命中（幀≈TMDB still 或幀內 title card 對上） | 高（可單獨或配 3／4） |
| 階梯 5 幀似某正集畫面 | commentary 型佐證，配 runtime 分級 |
| 淨係 3（窗口唯一）或 4（標題近譯） | 中 |
| 淨係 2（位置推斷）或窗口多過一個候選 | 低 → 唔寫入 mapping，列用戶問題 |

**不准做**：位置推斷單獨作準；自動併粒度唔一致嘅特集；**以庫內 NFO 做
答案來源** — 庫 NFO 只係交叉核對參考，model answer 由外部來源推導。

## 1.6 Agent 流程（取代手動調號）

1. Decode torrent（`features/torrent`）→ 檔案樹。
2. 剝 group tags → 識別編號 scheme（§1.1 分類）。
3. 網上查證 TMDB（season 頁＋Wikipedia 集數表）→ 對表＋集數驗證。
4. 特集逐檔分類（§1.2 taxonomy＋junk 判準）。
5. 產出 episode-map（`tmdb_episode_id` 由 TMDB API／頁面補齊）＋信心評級。
6. 低信心／歧義項列清問用戶。
7. `task organize`＋`task nfo` 落盤 — 手動調號呢步由 mapping＋NFO
   任務完全取代；人手 scrape 保留做可選 enrichment（NFO 已載權威集數，
   scrape 唔會改號）。

## 1.7 16 torrent 實證結果表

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
| 新海誠 collection | 5×movie（見 §1.4） | 導演 collection；星之聲 TV/DVD 兩版本 | 高 |
| 钢铁侠3 | movie/68721 | 單片 4K HDR＋外掛 ass；檔名無年份，hash 名 torrent | 高 |
| 天氣之子 BDMV | movie/568160 | raw disc 5 碟 → remux 先 | 高 |
| YuYuYu franchise 全包 | tv/71493＋3 movie＋tv/117786 | 章節 folder→season 子範圍（一季跨兩 folder）；`[00]`→S0E7；Churutto→117786 S1；三部曲＝S2E1–6 另一 cut；139 檔中 55 叙事＋84 junk | 高 |
| Kyoukai no Kanata（Anaskali） | tv 待查 | S1 E1–12；`00 OVA`＋Idol Saiban #1–5 → S0（EXX 待查） | 中（用户 note 佐證，未深查） |
| Tasogare Otome（ANK-Raws） | tv 待查 | S1 E1–13（**E13＝隱形特集 S0E1，用户 note 佐證**）；CM/PV/Info/Creditless＝junk；Audio commentary flac＝junk sidecar | 中（用户 note 佐證，未深查） |
| Carnival Phantasm（VCB 全包） | tv/43295 | S1E1–12；root `[EX Season 01/02]`→S0E2/E3、`[Fate/Prototype]`→S0E4、`[Special Season]`＝三段合併（コハエース＋ひびちか＋デート編，粒度衝突 flag）；`SPs/[SP01]–[SP03]` 無 descriptor → 逐檔三分類（SP01/SP03 有敘事、SP02＝commentary；Ilya's Castle 於 VCB split 兩 part） | 中（SP 三檔未逐項拍板） |

詳細逐檔映射表＋引證（TMDB/Wikipedia URL）存 session 研究記錄；低信心
項列待用戶逐項拍板。

### 1.7.1 Live census（2026-12-21，1935 個真 .torrent＋用戶媒體庫 213,019 檔）

**供給面**：nyaa 三類 recent＋Ma10p／x265_flac／Fin pack strata＋歷史 strata
（Exiled-Destiny／OZC／a4e／Chihiro／DmonHiro／Leopard-Raws／HorribleSubs／
Remux／Concert／DVDRip／Tokusatsu）＋acg.rip 深頁。年份 2010–2026 全覆蓋
（遠古佔 30%）。dmhy 由 dev PC 網絡攔截，待可達主機重跑（census.py 可重用）。

**需求面（用戶媒體庫 ground truth，SMB 媒體庫）**：動畫庫 636 套／
189,837 檔、movie 庫 433 部／20,530、series 庫 9、演唱會庫 18——呢個先係
「會 encountered 嘅嘢」嘅真分佈。

**覆蓋矩陣（scheme × 供給面檔數 × 用戶庫檔數）**：

| Scheme | 供給面 | 用戶庫 動畫 | 結論 |
|---|---|---|---|
| bare NN | 8,652 | 11,846（41%） | 用戶主糧，覆蓋足 |
| EpNN／ENN 前綴 | 20,146（58%） | 少量（E-D 舊式） | 供給面最大 scheme，§1.1 新增規則 |
| SxxEyy | 2,171 | 981（4%） | 場景 WEB-DL 生態＝on-air RSS v2 主形態 |
| SxxEyy 絕對（E>200） | Conan S01E1284 實證 | — | 新規則：flag 逐項審，唔直接映射 |
| 第N話 CJK | 136 | 752（Snow-Raws 548） | 用戶實用 scheme，§1.1 新增規則 |
| SPxx bare | 136 檔／29 torrent | 1,338 | §1.1.1 家族②實證擴大 |
| SPxx-N 多 part | Bakuon!! SP01-1 | — | 新 scheme，§1.1 |
| fractional NN.5 | 573 | 139 | 覆蓋 |
| E NN(.5) 插集 | 80（OZC tokusatsu） | — | tokusatsu BD box 常規，§1.1 |
| #NNN hash | 270 | — | DVD 代 raw 組慣例，§1.1 |
| junk token | 1,059 | 2,904＋IV 200+ | 詞表已全數入 §1.2（含 IV／Teaser／MV／Digest／Drama／Menu_N／EPxx_NCED） |

**生態結論**：

1. 用戶主生態＝VCB-Studio／Nekomoe／Snow-Raws／DMG 系 BD pack（庫内
   220 套 VCB 系、EXTRA 佔 86%、86% 套帶字幕）——Part 1 判定書就係為
   呢個生態寫，方向正確。
2. 場景式 WEB-DL（ToonsHub／KAF／Tsundere 每集單檔）佔供給面 53%，但
   唔係用戶現行 usage；只喺 on-air RSS（A4/v2）先會掂。
3. 內容分類面：series＝SxxEyy 場景式（MagicStar）；演唱會＝BD
   自成結構（多碟、Documentary、舞台映像、67% EXTRA）；tokusatsu BD
   box＝E NN.5 插集。skill v1 唔處理 lives／tokusatsu，記入非目標。
4. Folder 名完全唔可靠（live 觀測 Extra／Extras／映像特典／未収録CM集／
   Digital Gallery／English Subtitles／Bonus／CDs／SPs／Films／OAV）；
   file token 係唯一訊號（印證鐵律）。
5. 多季單 torrent 實證：Mato Seihei S1+S2（156 檔）→ per-season rows＋
   task split 鏈真實需要。電影 collection 實證：Legend of Hei 1-2、
   Dirty Pair Films＋OAV。
6. D18／D8 詞表全數 live 命中（chs／cht／sc／tc／gb／简／繁＋CHS&CHT／
   SRTx2／内嵌／双语／简繁内）；big5 未見（表保留）。
7. REPACK／v2／rev 版本標記 live 出現 → replace 場景觸發詞；Vol.N 部分
   季 BD（mono Vol.1）→ 合法部分內容，Done 照計。

證據＋腳本存 `torrents/census-20261221/`（gitignored）：census.json
（1935 torrent 全記錄）、lib_census.json（四庫全記錄）、census.py／
lib_census.py（可重跑，dmhy 補跑用）。

**範圍聲明：本部分只研究 torrent 結構。現有媒體庫（B 軸）對表係下一階段**，
另行處理。

---

# Part 2 — 判定矩陣（torrent 內容 × 現有媒體）

判斷矩陣，用嚟決定一個 release 點樣行。路徑詞彙以 `formats.md` 為準；
狀態同 stage 規則以 `workflow.md` 為準；deploy 語義以 `workflow.md` §Deploy
為準。

## 2.1 軸線

- **A 軸 — torrent 內容**（organize 之前用 `inventory` 檢查 staging 得出）. 
  標準化 A1–A11：A1 單一電影、A2 一季完整 pack、A3 多季已完結、
  A4 on-air／未完結季、A5 只有特別篇、A6 多電影、A7 多劇集 collection、
  A8 電影＋劇集混合、A9 淨 extras／字幕、A10 partial 揀選下載、
  A11 單一集。（T1–T7 係用戶語言別名。）
- **B 軸 — 同一 show/movie 喺 `library_root` 下有冇現有媒體**
  （deploy 規劃之前由 agent 檢查檔案系統得出）。

## 2.2 判定

- **Standard**：完整流程 `bind → stage → organize → nfo → verify → deploy new`。
- **Replace**：同一條流程，但用 `deploy replace`，必須用戶明確審批。
- **Manual**：流程照行，但個分岔需要用戶決定；冇一條直路 CLI 路徑 — 停低問。
- **Blocked**：喺 stage 或 organize 之前停低；只報告，除咗 `task sync`
  嘅證據寫入之外，唔郁 Notion 狀態。

檔案層面嘅阻擋永遠唔會寫 Notion `blocked`；`blocked` 只會由 qBittorrent 證據經
`task sync` 寫入。檔案層面嘅問題只向用戶報告，row 保留現時嘅判斷狀態。

## 2.3 矩陣（按情境本質分組）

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
| M05 | A2 一季完整 pack | show 存在，該季 folder 冇 | Replace — 純新增（已實現，見 `replace.py` pure-add） |
| M14 | A5 只有特別篇 | show 存在，`Season 00` 冇 | Replace — 純新增（同 M05） |

### 組 4 — 對等替換（candidate 覆蓋齊 target，零損失）

| M | Torrent 內容 (A) | 現有媒體 (B) | 判定 |
|---|---|---|---|
| M02 | A1 單一電影 | 同名 movie folder，唔同 release | Replace（明確審批） |
| M06 | A2 一季完整 pack | 同一季存在，完全重疊 | Replace（明確審批） |
| M10 | A3 多季已完結 | show 存在，torrent 覆蓋晒全部季 | Replace `scope series` 或逐季 loop（明確審批） |
| M15 | A5 只有特別篇 | show 存在，`Season 00` 存在 | Replace `--scope season --season 0`（明確審批） |

### 組 5 — 有損失替換（candidate 覆蓋唔齊 → Manual）

| M | Torrent 內容 (A) | 現有媒體 (B) | 判定 |
|---|---|---|---|
| M07 | A2 一季完整 pack | 同一季存在，candidate 缺 target 檔案 | Manual — 呈現 diff 證據＋問意圖；意圖記入 `Context` |
| M11 | A3 多季已完結 | show 存在，target 有 torrent 冇嘅季 | Manual — 呈現證據＋問意圖；意圖記入 `Context` |

### 組 6 — 內容結構封鎖（torrent 本身唔可收錄）

| M | Torrent 內容 (A) | 判定 |
|---|---|---|
| M12 | A4 on-air／未完結季 | Blocked — 等季完結 |
| M16 | A6 多電影 | Row 建立流程：agent 呈現逐項事實＋建議開 row，批准後逐部戲行正常 M01 流程。已實現：`notion row-create`＋`task bind --job-suffix` 拆 job＋`task split`（agent 寫 split-plan，CLI 驗證後搬入 `<staging>/_items/<name>/`，M16/M17 staging 鏈閂埋） |
| M18 | A8 電影＋劇集混合 | Blocked — 先拆（T4 同 Q 題一齊深入行） |
| M19 | A9 只有 extras／字幕，冇主影片 | Blocked — 唔係媒體 release |

### 組 7 — 需用戶拆解／個案判定（Manual）

| M | Torrent 內容 (A) | 判定 |
|---|---|---|
| M17 | A7 多劇集 collection | Row 建立流程：呈現逐 show 事實＋建議開 row，批准後建立；拆開或逐劇審批。已實現：同 M16（`task split`＋`--job-suffix`） |
| M20 | A11 單一集／部分季（任何 B） | Manual — A10 家族：問用戶意圖，意圖記入 `Context` |

## 2.4 Agent 檢查（每次都做，deploy 規劃之前）

1. `inventory <staging_root>` → 將內容分類入 A1–A11。
2. 讀 `library_root`（或 `--target-root` 候選）→ 分類 B 軸。
3. 一個 release 對應一個 Notion row；多個 match → 停問用戶；零 match →
   呈現事實＋建議開 row，批准後用 `notion row-create` 建立。
4. 任何 deploy 之前要 `verify_status == "passed"`（CLI 會強制）。

## 2.5 Replace 審批

- 每次 deploy 都要用戶審批（dry-run JSON 就係 plan artifact）。
- 預設季級 scope；全劇 scope 要明確審批。
- `--delete`（舊名 `--allow-partial-replacement`）要用戶
  明確接受 target 獨有嘅檔案會被掟入 backup。
- Backup 永遠唔會自動刪除。

## 2.6 詳解

### M01 · M04 · M09 · M13 — 全新收錄（`deploy new`）

- Entry：標準流程；movie 用 `organize movie`，series 用已審批 mapping 嘅
  `organize series`。
- 檢查：`destination_root` 必須唔存在；多季／特別篇嘅 mapping 先經用戶審批。
- 審批：deploy dry-run plan。
- 指令：`task verify series|movie`、`task deploy new`。
- Notion：標準狀態；stage 到 `done` 之後由 `task sync` 寫 `done`。
- 失敗：destination 已存在 → 錯誤，stage 唔會前進；agent 重新檢查 B 軸。
- Done：deploy exit 0 → `task sync` → `done`。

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
- 行動：唔 deploy、唔郁 Notion；報告重複，row 保持原狀（通常 `done`）。
- 歧義 → 停，附兩邊 inventory 對照問用戶。Notion `done`／TMDB ID 係
  context 唔係證據。

### M05 · M14 — 為現有 show 加新一季／特別篇 folder

- 語義（CLI 已決定要修）：`deploy replace --scope season --season <n>` 喺
  destination 季 folder **唔存在**時 → 唔做 backup（冇嘢好 backup），
  直接 promote candidate 季 folder 入 `target_root/Season {n:02d}`
  （零填充）。Folder 存在 → backup + swap。同一改動覆蓋 `Season 00`（M14）。
- Show-level 繼承唔做：season swap 唔掂 target show root。
- 審批：dry-run 明示「呢季係新增，冇 backup」。
- 指令：`task verify series`、`task deploy replace --scope season --season <n>`。
- Done：deploy exit 0 → `task sync` → `done`。
- （實作狀態：已實現，見 `replace.py` pure-add。）

### M06 — 同一季、唔同 release group（`deploy replace --scope season`）

- Entry：標準流程；deploy 分岔。
- 檢查：dry-run `missing_files` 必須係空（target 嘅集數／extras 全部
  喺 candidate 入面，或者係可繼承嘅 `.nfo`／artwork）；target 嘅
  `Season NN` folder 必須存在。
- 審批：replace 一次過審批；要講明 backup 後綴同損失（`missing_files`
  係空嘅話就冇損失）。
- 指令：`task deploy replace --scope season --season <n>`。
- Notion：標準狀態；檔案層面嘅阻擋唔會寫 `blocked`。
- 失敗：`missing_files` 唔係空 → 落 M07。
- Done：deploy exit 0 → `task sync` → `done`；報告 backup 路徑。

### M07 — candidate 缺 target 檔案（Manual）

- 冇通用規則。Agent 呈現 diff 證據（replaced／lost／gained 計數＋
  collateral 逐項）→ 問用戶意圖 → 意圖經 `set-context` 記入 `Context`。
- CLI `--delete`（舊名 `--allow-partial-replacement`）仍然存在做逃生門，但唔做流程化 gate：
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
- **M11** target 有 torrent 冇嘅季：Manual— 呈現證據
  （例如全劇 swap 會將多出嘅季掟入 backup）→ 問用戶意圖：
  只逐季處理有覆蓋嘅季，定停。意圖記入 `Context`。
- 冇現有 show → M09。Done：同 M06。

### M12 · M16–M19 — Blocked

- M12 on-air：等季完結。
- M16 多電影／M17 多劇集：row 建立流程— 呈現事實＋建議＋批准；
  M18 混合：用戶先拆 release。
- M19 冇主影片：唔係媒體 release。
- 共通：喺 stage／organize 之前停；只報告；唔郁 Notion 狀態
  （`blocked` 只由 qBit 證據經 `task sync` 寫入）。

## 2.7 Done 條件（所有有執行嘅情境）

Deploy exit 0 → job stage `done` → `task sync` 寫 `done`
（終端狀態，永不降級）。報告 release 名、destination、集數範圍、
extras 數目、replace 結果同 backup 路徑。人手 scrape 同 Jellyfin scan
係 Done 之後嘅可選步驟，永不回退 `done`。
