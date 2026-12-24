# 項目狀態：決策記錄 × fixture 規格

進行中記錄（living log）唯一權威。契約（`formats.md`／`workflow.md`）同
判斷知識（`analysis.md`）反映已落實嘅決定；狀態變更一律寫入本文件。

**Contents**

- 快速拾取（新 session 由呢度開始）
- 1.1 決定
- 1.2 提案（全部已採納／解決；記錄保留）
- 1.3 開放情境
- 1.4 逐 torrent 拍板記錄（Q1–Q10 全部已解，2026-12-21）
- 1.5 背景事實（非決定）
- 1.6 Hardening H1–H8（oracle 修訂版；用戶 lgtm 全採）
- 1.7 待辦批次
- 2.1 身份池（全部虛構）
- 2.2 FX-01 — 一季包＋純數字＋具名 OVA＋[SPxx] 分類桶
- 2.3 FX-02 — 中文標題 S2 包＋[S2] token＋外掛字幕＋offset mini-series
- 2.4 FX-03 — 絕對編號跨季＋fractional＋OAD token＋總集篇＋多組聯名＋獨立 movie
- 2.5 FX-04 — franchise 章節包
- 2.6 FX-05 — 多版本單 movie
- 2.7 FX-06 — 導演 collection（兩版本同片）
- 2.8 FX-07 — hash 名 4K 單片＋外掛字幕
- 2.9 FX-08 — 單集 WebRip（A11／M20）
- 2.10 FX-09 — BDMV raw disc
- 2.11 FX-10 — 顯式 SxxExx 一季（高信心 baseline）
- 2.11.1 FX-11 — SPs 無 descriptor 真偽混合（VCB Carnival Phantasm 型；D16）
- 2.11.2 FX-12 — SPxx-N 多 part 特集（VCB Bakuon!! 型；D20 census）
- 2.11.3 FX-13 — 場景式 SxxEyy 絕對集數（Conan S01E1284 型；D20 census）
- 2.11.4 FX-14 — 第N話 CJK 編號（Snow-Raws 型；D20 census）
- 2.11.5 FX-15 — EpNN 前綴舊式（Exiled-Destiny 型；D20 census）
- 2.11.6 FX-16 — tokusatsu E1.5 插集（OZC BD box 型；D20 census）
- 2.12 覆蓋矩陣（由樹重生）
- 2.13 已知覆蓋缺口（明記）

## 快速拾取（新 session 由呢度開始）

- **現行規則住邊**：判斷知識＝`analysis.md`（結構識別＋矩陣 M01–M20）；
  流程行為＝`workflow.md`（狀態表／服務契約／deploy 語義）；數據形狀＝
  `formats.md`。呢份文件係決策 ledger＋待辦，唔重複規則内容。
- **實作狀態**：2026-12-24 逐項核對 code 後，D/P/H 行嘅「待辦」字眼已移除；
  決定以 code 為準。`--finalize` 實際指令係 `task deploy finalize`。
- **下一步**：用户覆核 D26（AFK 授權 agent 拍板；docs 已改，code lane 並行）、
  live canary（`init --live`，等有效 token＋NAS 可達）、
  live `CONTEXT.md` 改版（NAS 通咗）、B 軸對表；iteration-2 eval
  （收 provider facts 測判斷層）與問題框架待用户拍板。
- **已落地**：CLI 批次 #1/#2、fixture FX-01–16、eval suite＋iteration-1；
  D26 docs wave（2026-12-24，SKILL.md／references／scripts README／CONTEXT template）；
  D27 preflight（2026-12-24，用户拍板 `preflight`／英文 `message`／CLI 決定
  job-root state；CLI＋contract snapshot＋docs 落地）。
- State: 2026-12-24 · 決定 D1–D27 完成（D26 於 AFK 授權下由 agent 拍板，待用户
  覆核；D27 用户 2026-12-24 拍板：`preflight` 指令名、英文 agent `message`、
  job-root state 由 CLI 決定. supersede D21/D22 舊 property 措辭、D25 舊 env 位置流程、舊 type flag.
  D19–D21 agent 於 AFK 授權下拍板. 用户覆核 2026-12-22：D20/D23 批准、
  D19 經 40%＝最大 video byte size 確認後批准、D21 經 D22 supersede 視為通過）
  、Q1–Q10 全解、提案 P1–P7＋P8/P9/P11 全採納（P10 dmhy 補跑外部待辦）. 
- 規則：〔決定〕只限用戶明確拍板（或用戶明確授權 agent 拍板，會標明）；
  其餘一律提案／開放。

---

# Part 1 — 決策記錄

## 1.1 決定

| # | 情境 | 決定 |
|---|---|---|
| 1 | A1 電影 × 相同 release 已存在（M03 duplicate） | 重複判定＝三層全吻合：release tag／group ＋ 主影片相對路徑集合 ＋ 逐檔 byte size。全吻合 → skip（唔 deploy、唔郁 Notion、報告重複）。集合唔同 → 唔同 release → **M02**／M06。多 extras → 超集 → M02 審批。歧義 → 停，附兩邊 inventory 對照問用戶。Notion `完成`／TMDB ID 係 context 唔係證據 |
| 2 | 為現有 show 加新一季（target 嗰季 folder 冇，M05/M14） | **修 CLI 語義**：`deploy replace --scope season` 時 destination 季 folder 唔存在 → 唔做 backup，直接 promote candidate 季 folder 入 target show，目的地必用零填充 `Season {n:02d}`（`_season_dir` fallback 唔補零嘅 trap）. 存在但空嘅 folder 同 backup+swap branch，顯式測試. dry-run 純新增時報 `backup=None`＋「新增，冇 backup」. candidate 多出嘅其他季 dry-run 要列出留在 organize_output_root. `_blocking_missing` 對不存在 destination 回空係意外正確 — 加顯式測試鎖住. 已實現（2026-12-24 核對） |
| 3 | Flag 改名（rsync 命名法） | `--allow-partial-replacement` → **`--delete`**。語義＝rsync `--delete --backup`（後者喺契約無條件開：backup 永不自動剷）。**文檔／錯誤訊息必須寫明「--delete 唔剷任何嘢，只准 target 獨有檔案入 backup」**（headline invariant 係 backup 永不刪，個名易誤讀）。舊名唔留 alias。影響：CLI＋`replace.py`＋tests＋`workflow.md` §Deploy＋`analysis.md` M07。已實現（2026-12-24 核對：`--delete`） |
| 4 | 組 5（M07/M11 有損失替換） | 冇通用規則可以寫（用戶結論：唔可能為所有人寫出通用指令）. 判定改 **Manual**：agent 呈現 diff 證據 → 問用戶意圖 → 用戶意圖／決定經 `set-context` 記入 `Context` row（契約唯一容許嘅 machine state 位）. 唔強制 `--delete` 流程化. 唔逐項 gate 自動化. Folder swap 維持現狀（用戶確認：跨 group 換 release 慣用成個 folder 換，唔做 overlay）. 之前嘅 identity-reconciliation gate 提案撤回，只可做唯讀 diff 呈現 |
| 5 | Partial torrent 嘅發現要記錄 | Agent 偵測到 torrent 係 partial 嘅嗰一刻（任何時點：matching／bind 前／stage 前）就要經 `set-context` 記入 `Context`：partial 事實（例如 selected/total 檔案數、偵測時點），唔只記用戶意圖答覆。發現→記錄→問意圖→意圖再記錄，全程入 `Context`。**注意 `set-context` 係全塊替換：每次寫都要帶累積塊（發現事實＋意圖），唔可以寫 delta，否則第二寫沖走第一寫** |
| 6 | Season scope 刪除 show-level 繼承（oracle M4；2026-12-20 用戶授權「do the best」由 agent 拍板） | `replace.py` season scope **刪除 `_inherit(target_root, candidate_root, show_level=True)`**：copy 入 candidate root 嘅 tvshow.nfo／artwork 永遠孤兒喺 organize_output_root（swap 只郁 season folder），backup rename fail 嗰陣污染 candidate；pure-add 模式下定義上冇用。Season 級繼承照舊 — 嗰個先有用。已實現（2026-12-24 核對） |
| 7 | 座標軸統一（oracle M2；2026-12-20 用戶授權「do the best」由 agent 拍板） | A 軸標準化 **A1–A11**（A10＝partial 揀選下載、A11＝單一集），`analysis.md` 定義一次；T1–T7 保留做 A 軸嘅用戶語言別名；新增矩陣 M20（單集／部分季 → Manual，A10 家族）。舊 S 對照表已移除 |
| 8 | Torrent 自帶字幕隨 organize 搬移（2026-12-20 用戶更正，取代「凍結」表述） | ① Organize **要**將 torrent 自帶嘅字幕一齊整理，貼住對應影片（basename＋locale tag 照 `formats.md` 命名. 重用 `features/subtitles` pairing/naming/locale 模組）. ② 冇字幕嘅 media 要 **flag／remark**（經 `set-context` 記入 `Context`. 唔阻塞 Done）. ③ 判斷「有冇字幕」要計 **embedded soft subs**（mkv 内嵌）：有内嵌＝有字幕. **探測次序：ffprobe/mediainfo（權威）→ 冇 ffprobe 時由檔名 tag 推斷**（例：`[LoliHouse] ... [WebRip 1080p HEVC-10bit AAC SRTx2].mkv` — `SRTx2`＝内嵌兩條 SRT 軌. 同族 token：`ASSx2`／`SRT`／`ASS`／`内嵌`／`内封`／`Sub(BIG5,GB,en,jp)`／`CHS&CHT`／`簡日`. **`外挂`／`外掛`＝外置 sidecar**，唔係内嵌）. **冇外挂檔＋冇 ffprobe 時，兩種狀態都要 flag**：有 tag → flag 做「inferred」（中信心，未驗證）. 冇 tag → flag 做「uninferred」（無法判定）. Flag 記嘅係三態標籤（verified／inferred／uninferred，已實現：code 術語 `absent`＝probe 確認零内嵌＋零 sidecar 嘅最強缺字幕標籤），唔係 boolean. ④ Agent 仍然唔主動搜尋外部字幕. `task subtitles` standalone 指令照舊做用户自供字幕. 已實現（2026-12-24 核對） |
| 9 | Partial torrent 嘅 Notion row 更新（P4 採 Option A，2026-12-20 用戶拍板） | `task sync` 對 qBit 载完嘅 torrent **照寫 `下載完成`**（qBit 角度「揀選檔案齊」係事實，唔因 partial 扭曲）；partial 詳情（selected/total、偵測時點）經 `set-context` 記入 `Context`。A10a（未载完）唔寫嘢留 `下載中`；A11（row 已 `完成`）唔寫嘅 — 均照現契約 |
| 10 | Row 建立統一流程（2026-12-20 用戶拍板，取代「永不開 row」絕對禁令） | 適用全家族：**A6 多電影（M16）、A7 多劇集 collection（M17）、A3 多季多 row、跨 show／跨 movie collection**. 流程：agent 呈現逐項事實（標題／TMDB ID／年份／映射）→ **建議＋問用戶批准開新 row** → 用戶批准後 agent 建立 → 每項行正常 pipeline. **永遠唔靜靜雞開 row**. 零 match 係「報告＋建議＋停」，唔係「報告＋停」. 每個 item 要 job_id disambiguator. N row 各自收到 qBit 證據狀態. 已實現（2026-12-24 核對：`notion row-create`、`--job-suffix`） |
| 11 | 特集内容身份三分類（2026-12-21 用戶拍板；通用程序入 `analysis.md`） | SPs／特集資料夾内容**唔得靠 folder 名塞入 `Season 00`**：逐項做三方 TMDB 對表（母 S0 listing／standalone TV id／movie id）＋runtime 分級。用户既定偏好：**有自己系列身份嘅短篇 → standalone series（Churutto 型）；SPs 入面嘅電影 → movie entry**。雙 listing 揀一處；庫內 NFO 只做交叉核對，model answer 由外部來源推導 |
| 12 | 同故事兩版本照收＋no-guess 政策（2026-12-21 用戶拍板） | YuYuYu Washio 章：TV S2E1–6 同三部劇場版（428293/450150/461761）**兩邊都收**（各有自己 TMDB id，catalog 無衝突）。**No-guess 政策：任何身份／版本／cut 歧義一律問用戶，永不估** |
| 13 | 異常一律通知（2026-12-21 修訂：範圍收窄） | **異常＝流程層面失敗先算**：映射唔到嘅檔案／衝突／partial 揀選 → 通知＋記入 `Context`，永不自動補救。**模型有但 pack 冇嘅集數（尤其 S0／特集）＝release group 取捨，agent 無從判斷意圖 → 永不當異常、永不報缺**（用戶澄清：唔包含特集唔代表唔正確）。可見性由 mapping 審批時嘅中性覆蓋摘要承擔：pack 含乜 vs 模型集號有乜，只列事實唔落判語 |
| 14 | 對表範圍限定（2026-12-21 用戶拍板） | 對表只喺 **torrent 自我宣稱嘅覆蓋範圍內**做（範圍由 A 軸分類嘅 torrent 自身證據得出：標題 tag、folder 結構、pack 內編號連續性）。單季 pack 對三季 show → 只對嗰季；缺席嘅其他季／S0 **唔係缺口**（B 軸／M10–M11 家族）。配合決定 #13 修訂：範圍內嘅模型缺席同樣唔報缺，只喺 mapping 審批出中性覆蓋摘要。防 false alarm |
| 15 | 一檔多集支援（P6 採納，2026-12-21 用戶批准） | episode-map 加 `episode_end`（agent 側 mapping 真相）；NFO 生成落 `<episodenumberend>` — Jellyfin 源碼實證支援（PR #5166＋#12268：單 tag 或多 `<episodedetails>` block 都識合併），**檔名零改動**（起始集號由保留嘅檔名解出，Jellyfin 顯示跨集 entry 合併標題）。合併檔偵測鏈見提案 P7。已實現（2026-12-24 核對） |
| 16 | SP0X tag 語義（2026-12-21 兩個 curated torrent 實證，用户拍板 1+3） | `[SPxx]` 標籤零語義，永遠禁止 SPxx→S0Exx. 兩家族：①有 descriptor token（Moozzi2 型）＝group 類別序號，descriptor 落 junk 詞表，成組 junk. ②冇 descriptor（VCB Carnival Phantasm 型）＝group 對未命名特典嘅排序，真偽混合（SP01/SP03 有敘事、SP02＝commentary），逐檔入 `analysis.md` §1.2 三分類. commentary 型即使 TMDB S0 有 listing 都標註性質. 粒度衝突（Ilya's Castle split 兩 part／`[Special Season]` 三段合併）唔自動併. 同步：`analysis.md` §1.1.1＋§1.2 第 9 項＋§1.7 第 16 行. FX-11 fixture 補家族②案例 |
| 17 | 內容幀對照（2026-12-21 用户拍板：全套探納） | `analysis.md` §1.5 階梯加第 5 级：CLI `probe`（ffprobe：runtime／resolution／audio／subtitle tracks＝D8 embedded-sub 三態嘅事實來源）＋`frames`（ffmpeg 定點抽幀）→ agent 對 TMDB episode still／幀内 title card 視覺對照. 幀≈正集畫面＝commentary 型佐證（SP02 case）. ffmpeg/ffprobe＝外部 binary，optional：冇装照三態政策退化（filename tag／uninferable）. TMDB 冇 still → 降返 runtime 级. 0-byte fixture 冇幀 → 預期歧義. 信心評級表同步. 已實現（2026-12-24 核對：`probe`、`frames`） |
| 18 | 字幕 locale 政策（2026-12-21 用户 lgtm. 已實現） | 標準＝Jellyfin 源碼實證（ExternalPathParser＋iso6392.txt）：token 由尾倒掃、最後語言贏、任意解唔開字做 title、旗幟 default/forced/foreign/sdh/cc/hi、zh 家族原生支援. 規則：① 兩層 alias — 明示區域（zh-tw/zh-hk/zh-cn）passthrough，泛用（cht/tc/chs/sc）升 script-general（zh-hant/zh-hans）. ② dual-lang sub 揀非 native（episode-map 新欄 `series.original_language`，ISO 639-1，agent 由 TMDB 填）. 同語系變體落規則 ①. ③ native-only sub＝保留＋報告，**唔自動加 sdh 旗**（no-guess 精修，記錄偏離 lgtm 原文）. ④ 同名 collision → keep-all＋agent 提 signature（内容分析）＋用户批 → `task subtitles resolve`（rename plan 驗證＋套用）. 安全 token 次序 `<video>.<signature>.<lang>[.<flags>].<ext>`（語言全右，防 signature 搶語言位）. ⑤ vobsub `.idx`+`.sub` pair 原子搬. 字標小寫 canonical（zh-hant）對齊 iso6392.txt |
| 19 | Movie 主片／featurette 分類（2026-12-21 agent 拍板：AFK 自主授權下，標明待用户覆核） | `organize movie` 多 video 檔時：最大 byte size 者做主片照舊保留. 其他 video <主片 40% size → `EXTRA/`（trailer/featurette），列入 `extra_videos` 回報. 任何其他 video ≥40% → blocked（多版本，用户揀，對齊 analysis 多版本 case）. 單 video／零 video 行為不變. 阈値 40% 為保守 fail-closed 選擇：明顯 bonus 先自動分流，近似並列版本一律問人 |
| 20 | Live census 覆蓋＋新 scheme 規則＋fixture 擴充（2026-12-21，AFK 授權 agent 拍板，待覆核） | 供給面 1935 個真 .torrent（nyaa 歷史 strata＋acg.rip，年份 2010–2026）＋需求面用戶媒體庫 213,019 檔 census → analysis.md §1.7.1 覆蓋矩陣. §1.1 新 scheme 規則：EpNN／ENN、第N話、E NN(.5)、#NNN、SPxx-N、SxxEyy 絕對（E>200 一律 flag 逐項審）. §1.2 junk 詞表補 IV／Teaser／MV／Digest／Drama／Menu_N／EPxx_NCED. FX-12..16 fixture（P8／P9／P11 採納）. P10 dmhy 補跑留外部待辦 |
| 21 | Docs lane：runtime memory＋config library_roots＋init 指令（2026-12-21，standing AFK 授權 agent 拍板，待用户覆核） | ① Runtime memory：SKILL.md 指示 executing agent 讀寫 `<job_root>/.media-curator/CONTEXT.md`（agent 首用自建，repo 唔載該檔）——記 lesson learnt：用户糾正／偏好、執行時發現嘅庫怪位、非顯然 field context. 一行一條帶日期、唔刪只 supersede、用户明示規則先入、~150 行以上摺去 `CONTEXT.archive.md`. ② `config.example.jsonc`：`paths.library_roots` 做 Notion 類型→library parent map（plan A：agent resolve，CLI 照舊 flag-driven. unmapped 類型＝stop）. `staging_root` 唔再配置，改 derived default `<job_root>/.media-curator/staging/<job_id>/`. ③ 新 `init` 指令：idempotent 環境設定＋job root 檢查＋建 `.media-curator/jobs`／`staging`＋library root 驗證＋env var 檢查＋optional `--live` canary＋ffmpeg 缺＝report-only 〔D26 supersede：舊 property 措辭〕 |
| 22 | Init instruction ownership＋CONTEXT template paradigm（2026-12-22，用户拍板） | ① 新 `references/init.md` 完全擁有 init 指令（CLI vs agent 責任表、逐項檢查補救、CONTEXT.md 填寫流程、init stop conditions）. SKILL.md 淨低一行指針. ② Paradigm 2A：CLI `init` 種 `CONTEXT.template.md` 骨架（帶 `STATUS: template` marker），agent 行 init 時填 Environment／Host notes、刪 marker、用户批准先算真. 重跑 init 冇覆寫（已有測試釘住）. ③ Template 改名 `templates/CONTEXT.template.md`. `Show notes` 段刪——per-show 怪位改用普通 entry＋`show: <title>:` tag（段＝生命周期唔同先配有. title key 域唔構成生命周期）. ④ Environment 段機制推導：淨 share_root 標識符＋library_root/<類型>（share-relative、逗號有序：第一個＝預設 deploy、全部＝search space）. inventory 數字／top-level 盤點唔入檔. ⑤ absolute＝`MC_JOB_ROOT`＋relative 合成規則入 SKILL.md. Notion schema 參數化明確押後（用户決定，單用戶階段） 〔D26 supersede：舊 property 措辭〕 |
| 23 | Episode-map format＋process eval suite（2026-12-22，AFK 授權 agent 拍板，待覆核） | `evals/evals.json`（4 eval：FX-10 顯式對照／FX-12 SPxx-N 多 part＋junk 剔除／FX-16 E1.5 插集＋uninferable／FX-02 offset 轉換）＋`evals/grade.py` 機器 grader（`valid` 斷言直接行 CLI 同一個 mapping.py 驗證器. `--fixture` 強制每個 mapped file 喺 staging root 存在）＋`evals/golden/` 參考答案＋mapping-notes.json. 約定：approval flag 走 mapping-notes sidecar（approval 流程喺對話，唔喺 map schema）. Iteration-1：with-skill 4/4、baseline 3/4（fx02/fx16 baseline 自己行 grader＝污染，乾淨證據只 fx10/fx12）. iteration-2（收起部分 provider facts 測判斷層）待用户拍板 |
| 24 | Movie 多 video 分類 v3——判斷歸 agent，CLI 執行（2026-12-22，用户拍板） | D19 v1 嘅 40% 自動分流撤回. CLI 唔載任何 token 詞彙（v2 嘅 token 表亦撤——token 判斷＝判斷＝agent，歷史佐證：media-witch 嘅 episode-pattern auto 規則對電影係錯嘅，實際分類一直靠 TUI 人手）. 新行為：單 video＝CLI 自動. 多 video＝CLI 拒絕估（列名＋size），agent 判斷後用 `--main-video <名>` 指定主片，其餘全入 `EXTRA/`. mismatch／缺失＝錯誤列出現有 videos. 40% 降級做 agent 問用户嘅建議準則（<40% plausibly extras. comparable＝競爭版本），落 SKILL.md organize 段. Contract snapshot `task_organize_movie_dry_run` 重錄（加 `--main-video`） |
| 25 | env 檔搬離 skill 包——upgrade 安全＋用户揀位（2026-12-23，用户拍板） | scripts/.env 與包內 fallback 刪除：upgrade 會成包替換，秘密唔可以住喺包入面. init 新增 --env-location home|job-root（agent 先問用户揀邊位，唔揀唔種檔）. home＝per-user config dir（%APPDATA%／~/.config），job-root＝share 上 CONTEXT.md 隔籬（前提：share 禁匿名讀）. 載入鏈：真實環境變數 > MC_ENV_FILE > CWD .env > <job_root>/.media-curator/.env > home. home 喺 stripped 環境下測唔到就自動略過該 candidate. env.sample 由 scripts/ 搬入 templates/（隨 wheel 出貨），init 種檔永不 overwrite. init.md 記錄責任表新增 Env file 行＋问位流程 〔D26 supersede：env-location 位置流程〕 |
| 26 | Notion `Destination` 改名＋library roots＋Jellyfin kind＋env 檔分工＋init top-level 目錄（2026-12-24，AFK 授權 agent 拍板，待用户覆核. supersede D21/D22 舊 property 措辭、D25 env-location 部分、`--type` flag） | ① Notion property「類型」由用户改名 `Destination`：Select，值由用户自訂，skill 永不列舉、舉例或固定值. 全部 reference 改 `Destination`. 指令改 `--destination`（`notion list --destination <value>`、`notion row-create --destination <value>`），輸出 row key＝`destination`. 原依值嘅規則改用 release 結構表述. ② Library roots：`library_root/<Destination value>: <share-relative roots, comma-ordered>` 入 CONTEXT.md Environment. 一個值多 root 只限用户話佢跨 root. `init --library-root <Destination value>=<path>` 可重複，重複按次序 append. union filesystem 呈現一個 root 就係一個 root. docs 不列任何目錄名做例子或預設. ③ Jellyfin kind（series vs movie）＝agent 按 release 結構判斷——非 Notion field、唔 per-row 儲存. `Destination` 講 release 去邊，唔講 kind. ④ Env 檔：per-host home 檔只載 `MC_JOB_ROOT=<此 host 嘅 share root mount>`（Windows `%APPDATA%\media-curator\.env`，其他 `~/.config/media-curator/.env` 或 `$XDG_CONFIG_HOME/media-curator/.env`）. 共享檔 `<job_root>/.media-curator/.env` 只載 secrets／endpoints（`MC_NOTION_TOKEN`、`MC_NOTION_DATA_SOURCE_ID`、`MC_QBIT_URL`、qBit auth vars），永不載 `MC_JOB_ROOT`. 載入次序：真實環境 > `MC_ENV_FILE` > CWD `.env` > home 檔 > share 檔（後面唔覆蓋前面）. `--env-location` 同問用户揀位流程全刪. init 缺檔時種兩檔、永不覆寫、報 mismatch. ⑤ init 報 `top_level_dirs`（job root 直下一層非 dot 目錄）. agent 逐個問用户佢服務邊個 Destination value 或唔係 library，唔准由名／內容／例子推斷.  |
| 27 | Preflight 狀態檢查（2026-12-24，用户拍板） | 新唯讀子指令 `preflight`（唔寫任何嘢）：CLI 按 loader 次序（真實 env > `MC_ENV_FILE` > CWD `.env` > home 檔；share 檔唔算）解析 `MC_JOB_ROOT` 並報 `resolved_from`，唯一決定 job-root state（`no_job_root`／`job_root_missing`／`needs_init`／`needs_context`／`ready`）. 用户拍板：指令名 `preflight`、agent-facing `message` 用英文（每個 state 一條指令）、state 由 CLI 決定唔由 agent 推導. 輸出 JSON 必有 `state`／`job_root`／`resolved_from`／`context_file`／`top_level_dirs`／`message`；exit 0 只限 `ready`，其餘 1. Docs 只留「跟 `message`」指針，唔重複狀態表 |

## 1.2 提案（全部已採納／解決；記錄保留）

| # | 主題 | 内容 | 狀態 |
|---|---|---|---|
| P1 | CLI `diff` 指令 | `diff <a> <b>` top-level 唯讀，唔綁 job。輸出 file-level：逐檔 path/size/role/status＋verdict `duplicate`／`different_release`／`superset`／`subset`＋summary 計數。**唔用 hash diff**：證據模型就係路徑集＋size＋role（決定 #1）；SMB 讀内容計 hash 係災難；M07 呈現要逐檔 granularity。tag 模糊比較留 agent。服務 M03 重複判定＋M07 diff 證據 | 已採納 |
| P2 | replace 審批分級 | 零損失→一次審批；全劇 scope→明確審批；身份歧義→停；`deploy new`→一次審批；自動 replace 冇審批→永遠唔做。有損失分支已被決定 #4 取代（Manual＋問意圖） | 已吸收 |
| P3 | partial 偵測 | `qbittorrent files <hash>` 唯讀（今日 CLI 冇 call `/torrents/files`）：逐檔 path/size/priority＋selected/total。判定表：`progress<1`→未載完；`progress==1`+`completion_on>0`+有 priority 0→揀選下載；全>0→完整。服務決定 #5/#9 | 已採納 |
| P4 | partial 時 Notion row 點更新 | 決定 #9 採 Option A：sync 照寫 `下載完成`，partial 詳情入 `Context` | 已解決 |
| P5 | A2 × 同季存在 呈現方式 | 已被決定 #4 取代（Manual＋問意圖＋Context 記錄） | 已解決 |
| P6 | episode-map 支援一檔多集 | 決定 #15：`episode_end`＋NFO `<episodenumberend>`，檔名零改動 | 已採納 |
| P7 | 合併檔偵測鏈（P6 配套） | ① 檔名 range token（`24-25`／`24・25`／`24＆25`，最強）→ ② size 比例（vs 同季中位數 ~2×；0-byte fixture 世界都 work）→ ③ runtime（ffprobe／wiki 合併話註記）→ ④ TMDB 終話合體慣例。含糊 → no-guess 政策問用戶。判錯後果＝Jellyfin 少顯示一集 entry，可控 | 已採納 |

## 1.3 開放情境

### A 軸 taxonomy v2（用戶實戰版；T1–T7＝A 軸別名）

| # | Torrent 內容 | 對應矩陣 | 狀態 |
|---|---|---|---|
| T1 | 單一集（1 episode） | M20（A11） | 已覆蓋 |
| T2 | 完整一季 | M04–M08 | 已覆蓋 |
| T3 | 多季 | M09–M11 | 已覆蓋（row 建立流程已拍板，決定 #10） |
| T4 | 多季／單季＋movie 混合 | **缺口** — 現 M18 混合 Blocked；但 anime bundle（劇＋劇場版）係常見 case，結構同 M16 collection import 同族 | 未討論（等真實例子一齊行） |
| T5 | 單一 movie | M01–M03 | 已覆蓋 |
| T6 | 多 movie（續集，sequel） | M16 家族 | Row 建立流程拍板（決定 #10） |
| T7 | 多 movie（無關，collection） | M16 | Row 建立流程拍板（決定 #10） |

### Anime 特別篇擺位（用戶實戰補充）

同一個 torrent／show 入面，特別篇擺位有三種形態，仲可以並存：

1. **專屬 folder**（Season 00／Specials）— 現有流程直接處理。
2. **季 folder 入面嘅 SP／special 子資料夾或命名** — 靠 episode mapping
   分類（season 0），低信心 mapping 要用戶審批（現有規則）。
3. **「混入」正片集數**（例如 `Show - 05.mkv` 實際係 SP）— 同上，
   mapping＋用戶審批解決；agent 唔得單靠檔名判斷。

結論：特別篇擺位唔需要新 CLI 能力，需要嘅係 agent 偵測三種形態＋
用戶審批 mapping（`analysis.md` §1.2 已收 8 形態＋三分類程序）。

### 其餘開放

- A4 on-air RSS（M12）— 等季完結，暫時冇嘢要做
- T4 季＋movie 混合包 — 同未來真實例子一齊深入行

## 1.4 逐 torrent 拍板記錄（Q1–Q10 全部已解，2026-12-21）

| # | 項目 | 結論 |
|---|---|---|
| Q1 | 药屋 猫猫 [23]/[24] | → S0E49/E50（TVDB＋庫 NFO 吻合：第47話“友達”2025-06-30／第48話“仮面”07-07）；USJ 特別編（5 分 YouTube ONA）佔 E47/48，BD pack 冇含 |
| Q2 | AoT [88-90]/[91-94] | 規則獲批：S0 special 兼長片長度 → 三方對表；有獨立 movie id 做 movie entry，淨係 S0 有就認 S0 episode 無論 runtime（AoT Final Chapters 無獨立 movie id → S0E36/37） |
| Q3 | AoT Chimichara 逐日檔 | 假設收回：檔案係逐 BD release 打包（S1 批 9 檔＝TMDB S0 chibi 9 集，S3 批 7 檔＋TFS 批 2 檔同系列後續），同 TMDB 集數 1:1；映射機械式（release 次序＋放送日＋runtime，跳過 OAD 集） |
| Q4 | TenSura [48.5]/[65.5] | → S0E14「閒話：迪亞布羅日記」／S0E15「閒話：魯米納斯回憶錄」（庫 NFO 證實；model answer 由 TMDB/放送表推導，庫 NFO 只做核對） |
| Q5 | TenSura S0 缺口 E02/E03/E16 | E2/E3＝OAD Series 01/02，torrent 冇 → 按決定 #13：唔報缺，mapping 審批出中性覆蓋摘要 |
| Q6 | Guren no Kizuna | 獨立 movie（876792），唔當 S0 特集 |
| Q7 | Churutto 歸屬 | 決定 #11：standalone series（tv/117786 S1）優先；SPs 内容做三分類，唔盲目入 Season 00 |
| Q8 | YuYuYu `[00]` 版本 | → S0E7「ひだまり」24 分回顧（2017-11-18）；「47 分版→S0E20」假設撤回 — 47/48 分係 Washio 劇場版 2/3，S0 全部 20 集都係 2017 年 |
| Q9 | Washio 三部曲 vs S2E1–6 | 決定 #12：兩邊都收；no-guess 政策 |
| Q10 | IV 系列映像 | 照 junk → EXTRA |

（B 軸相關 — 新海誠拆定掉、钢铁侠3 replace、天氣之子 remux、Violet skip —
**唔喺現階段範圍**，B 軸對表開工先處理）

## 1.5 背景事實（非決定）

- CLI 冇 checksum（`staging.py` 明言）。`diff`／`qbittorrent files` 已實現（P1/P3）。
- `_blocking_missing` 對 target 季 folder **每個**檔案要求 candidate 覆蓋
  （除 `.nfo`/artwork 可繼承）— M07 場景嘅證據基礎；判決已改 Manual
  （決定 #4），flag 逃生門改名 `--delete`（決定 #3，待批次）。
- Organize 今日唔搬字幕（決定 #8 落實後失效）→ **過渡期** candidate 季
  folder 冇 target 字幕 → M07 `missing_files` 必含字幕。
- qBit `progress` 按**已揀**檔案計；`progress == 1` 唔代表齊；
  priority 0（`/torrents/files`）先係真相（P3 將提供數據）。
- A10 用戶陳述：partial 通常係明知有更新版／檔案新增而故意揀部分；
  通用規則難寫俾所有人 → Manual、個案拍板（決定 #4/#5 已落實）。
- Gate 次序：matching（季感知，unmatched 報告＋建議開 row，決定 #10）→
  A10 gate → B 軸（檔案系統為準，row 只係 context）→ 審批。
- `done` terminal 永不降級；sync 見 row `done` 唔寫；
  row 係 context，B 軸睇 `library_root` 實況。
- 底線（永遠適用）：唔靜靜雞部分 replace；deploy 要 verify passed＋審批；
  損失列清；agent 永遠唔剷 torrent／backup。

## 1.6 Hardening H1–H8（oracle 修訂版；用戶 lgtm 全採）

背景：用戶要求以 idempotent／recoverable／atomic／traceable 四個角度
硬化流程（多 PC 不同時操作、SMB mount、跨 OS）。Oracle 對住 code 逐項
驗證後修訂。**放棄項（oracle 確認全部合理）**：跨 volume 事務式 deploy、
真分散式鎖、Notion 孤兒上傳清理、byte-level staging 續傳。
**附帶確認：多 PC 同時操作唔安全，串聯使用係用戶承諾（H7 只做可見性）。**

| # | 提案（修訂後） | 狀態 |
|---|---|---|
| H1 | Stage copy 入 `<name>.part`，完成先 rename（同 dir rename 喺 POSIX／SMB／NTFS 都係原子）. 已有 final 同 size → skip. **唔同 size → 報錯等人手處理**（今日係靜靜雞 skip，bug）. `.part` 殘留 → 剷咗重 copy. **Organize pre-flight 拒絕 staging 入面有任何 `*.part`**（防 `.part` 被掟入 EXTRA）. staging docstring＋workflow §Transfer rules 同批次改 | 決定 |
| H2 | `_plan_episodes` 將「source 缺＋destination basename 存在」歸類做 `already_placed`（skip 唔係 error）— 今日重跑半截 organize 會成個 abort（mapped.py 嘅 plan error abort）。兩邊都存在且唔係 samefile → 照舊 conflict error。唔好單靠 inventory.json size（stage 後過時） | 決定 |
| H3 | **Deploy-only** pre-flight：candidate 同 destination 要同 `st_dev`＋同 mount prefix，唔同 → 拒絕（今日 Path.rename 已經跨 volume hard-fail，H3 只係整明確）。Organize 豁免（shutil.move copy+delete fallback 允許，唔好撞「organize move default」契約） | 決定 |
| H4 | Replace 三態偵測：intact／backed-up（backup 在＋target 缺＋candidate 在）／promoted（target 新＋backup 在＋candidate 唔在）＋inherit-crash（良性唔理）. **加 deploy-new／pure-add finalize window**：destination 在＋candidate 唔在＋job stage verify → 報告狀態，`--finalize` 推 job 到 done. **Flags 唔 prompt** — CLI 報 JSON，agent 問用戶 resume／rollback／finalize | 決定 |
| H5 | 共用 retry wrapper：timeout／5xx／reset 退避重試 3 次；429 按 Retry-After；其他 4xx 唔重試；qBit 401/403 re-login 一次；exception 帶 status code（今日靠字串解析）。Retry 範圍：唯讀＋idempotent PATCH（status/context）；`add_torrent` 唔重試。**History 唔寫 per retry** | 決定 |
| H6 | `history[]` 寫入 job.json（每 task 完成一次，UTC ts，cap 50 剝舊）。`job.save` 已係原子（mkstemp+fsync+replace），中斷寫入安全。**要同批次加 `OPTIONAL_KEYS`＋formats.md optional keys，否則 loader 逐個 load 都 raise unknown keys** | 決定 |
| H7 | `last_host`＋`last_op_ts` 入 OPTIONAL_KEYS 同批次。可見性，唔係鎖 | 決定 |
| H8 | `shutil.disk_usage` pre-flight（stage＋copy-mode organize）。**Case-fold 撞名檢查：stage 自身 pair list 內＋對已有 destination**（Linux torrent 可含 `Show.mkv`＋`show.mkv`，去 case-insensitive volume 第二個會靜靜雞 skip → staging 唔齊） | 決定 |

附帶（oracle minor）：`workflow.md` §Transfer rules「No copy checksum or
size verification」已經漂移（fileops copy mode 實際有 size 驗證）— 同批次
改寫；`--delete` 命名喺全部 H 文本對齊決定 #3；Windows sharing
violation 錯誤訊息要提示「close players／scanners 再重試」。

## 1.7 待辦批次

- 1. **CLI 批次 #1 — 已實現 2026-12-21**（probe／frames、diff、qbittorrent
   files、episode_end／`<episodenumberend>`、pure-add、`--delete`、繼承刪除、
   organize 搬字幕＋embedded-sub 三態、H1–H8 hardening、`notion row-create`＋
   `--job-suffix`、`deploy finalize`）。殘餘：live canary（qBit／Notion／SMB）、
   真 ffmpeg 路徑未跑。

- 1a. **批次 #2（D18/D19/split/K 債）— 已實現 2026-12-21**（commit 3c5ef65）。

- 1b. **Accuracy infrastructure — 已實現 2026-12-21**：FX-01..11 實體化
  （0-byte 樹，Windows MAX_PATH 裁定：章節 folder 前綴縮短、SPs 短名
  token、`[Neko／Prototype]` 全形斜線——結構特徵不變）. hypothesis
  property tests（naming total function／區域 passthrough／family
  closure／language-rightmost／mapping 範圍不重疊／folder_name fail-closed
  ／resolve 全有或全無）——即場捉到真 bug：`normalize_locale_token` 唔
  strip 空白（`"zh-tw "` 原樣過關），已修. CLI contract snapshots
  （18 個 payload 凍結，`MC_RECORD_CONTRACTS=1` 重錄）. 測試 953 passed. 

- 1c. **Live census 2026-12-21 — 已記錄**：1935 個真 .torrent（nyaa 三類
  recent＋pack＋歷史 strata＋acg.rip 深頁. dmhy 由 dev PC 網絡攔截，
  待可達主機重跑）＋用戶媒體庫 213,019 檔（animations 636 套／
  movies 433／dramas 9／lives 18）→ analysis.md §1.7.1 覆蓋矩陣. 
  供給年份 2010–2026 全覆蓋. 新 scheme 已入 §1.1：EpNN／ENN、
  第N話、E NN(.5)、#NNN、SPxx-N、SxxEyy 絕對（E>200 flag）. 
  新 junk 詞已入 §1.2（IV／Teaser／MV／Digest／Drama／Menu_N／
  EPxx_NCED）. 證據存 `torrents/census-20261221/`（gitignored）. 

- 1d. **Docs lane（D21）— 已實現 2026-12-21**：SKILL.md runtime memory
  指示（讀寫 `<job_root>/.media-curator/CONTEXT.md`，agent 首用自建，
  repo 唔載 user 資料）；`config.example.jsonc` 新形狀（`job_root`＋
  `library_roots` 類型→parent map、`staging_root` 移除）；`SKILL.md`
  加 `init` 指令、bind `--staging-root` optional；`formats.md` 路徑詞彙
  對齊。

- 1e. **Skill-construction research applied — 2026-12-21**（來源：
  Anthropic skill authoring best practices／agentskills.io spec／
  OpenAI skill-creator FAQ／Vercel skill evals，引證存 session）：
  ① SKILL.md 壓到 261 行／1260 詞（Anthropic 官方 cap＝500 行. 
  佢自家 pdf skill 314 行、skill-creator 485——pipeline skill
  261 屬正常密度）. ② >100 行 reference 補 TOC（官方要求，
  formats／analysis／status／workflow 四檔齊）. ③ trigger eval set
  曾撰寫後於 2026-12-22 應用户裁決刪除——單用戶顯式驅動階段
  觸發風險唔咬（undertrigger 代價＝一句話可見可補），
  情境統計（Vercel 56% undertrigger）係 framework-knowledge
  skill 嘅情境，唔適用. 公開發佈嗰日重寫. 
  ④ 驗證結論：現行結構同官方 guidance 全面對齊（progressive
  disclosure 三層、references 一層深、§級指針、單一術語、
  description 推銷式列舉）. 

- 1f. **Runtime context 收編（2026-12-22）— 已實現**：`config.example.jsonc`
  刪除（library_roots 單一家＝runtime `CONTEXT.md` Environment 段. 
  類型可跨多 root：第一個＝預設 deploy、全部＝search space，
  值形 string | [string]）. Environment 段機制推導（淨 share_root
  標識符＋library_root/<類型>，inventory 數字／top-level 盤點唔入檔）. 
  absolute＝`MC_JOB_ROOT`＋relative 合成規則入 SKILL.md. 
  CONTEXT.md 目的語句入 SKILL.md read order（adaptation layer）. 
  trigger eval set 刪除（單用戶顯式驅動，觸發風險唔咬）. 

- 1g. **D26 docs wave — 2026-12-24**（AFK 授權 agent 拍板，待用户覆核）：
  SKILL.md／references／scripts README／CONTEXT template 按 D26 更新
  （`Destination` 改名、`--destination` flags、library roots 規則、
  Jellyfin kind 歸 agent 判斷、env 檔分工＋載入次序、init `top_level_dirs`
  逐個問用户）. code lane 並行同一批決定. 

- 1h. **D27 preflight — 2026-12-24**（用户拍板：指令名 `preflight`、agent-facing
  `message` 英文、job-root state 由 CLI 決定）：唯讀 `preflight` 子指令＋
  `media_curator/preflight.py`、`tests/unit/test_preflight.py`、contract snapshot
  `preflight.json`；SKILL.md workflow 合一步、init.md First-time setup 一行指針、
  scripts README 指令表. Docs 唔重複狀態表.

- 2. B 軸對表（SMB 庫存 NFO tmdbid 檢查法）＋B 軸相關開放問題

- 3. ~~Fixture 實體化~~（已於 1b 完成）

- 4. T4 深入行（等真實例子）

- Iteration-2/3 eval — 已跑＋收窄 2026-12-22（AFK 授權）：判斷層
  eval 三條（fx12/fx16/fx02 v2，收起 provider facts）. fx12 agent
  三個 SP 全部 stop＋flag（比 v1 golden 更正確——golden 虛構咗
  S0E2）. fx16 ladder PASS. fx02 首跑捉到跨 show 污染（羊的呢喃
  12 檔被映射 S0E25-36），文檔磨刀（analysis.md §1.5 offset 兩條
  硬前提＋SKILL.md §5 證據規則）後 iteration-3 重跑剔走 PASS. 
  四條 v1 eval＋golden/ 已刪——facts 餖到落口嘅判斷被 prompt
  預先解決，artifact 形狀由 CLI 驗證＋contract snapshots 機械保證. 
  主片編號 flag 降做建議（[S2]+集數吻合＝證據充分）. 用户裁定：
  mock TMDB server 唔做（mock 測程序唔測準確度）. 改用
  provider artifact（evals/providers/<id>.tmdb.json，TMDB 形狀
  生數據、零 release 側結論）——結論（如「SP02 冇 entry」）由
  agent 自行讀出，修 v1 嘅 spoon-feed 缺陷. iteration-4
  （artifact 形式）三條全 PASS：agent 讀 provider 數據推結論
  （fx12 三 SP stop. fx16 title 證據映射. fx02 用 provider 嘅
  絕對編號 25–48＋titles——artifact 令 relative vs 絕對嘅含糊
  自動消解，證實提案價值）. TMDB 證據層真查證等 real-show eval
  （census 真樹＋真 webfetch）. 
結果：fx12 agent 三個 SP 全部
  stop＋flag（比 v1 golden 更正確——golden 虛構咗 S0E2，斷言已修）. 
  fx16 ladder 跟足 PASS. fx02 首跑捉到跨 show 污染（羊的呢喃
  12 檔被映射 S0E25-36——虛構集數）. 文檔磨刀後（analysis.md §1.5
  offset 兩條硬前提＋SKILL.md §5 證據規則）iteration-3 重跑：
  跨 show 全剔走 PASS.  grading 修正一條：主片編號 flag 由
  強制降做建議（[S2]+集數吻合＋續故事＝證據充分，E>200 規則
  唔觸發）——判斷位記錄在案，遇到真誤導 release 再收緊. 
6. 問題框架（Asking the user 五件套：Context/Facts/Options/
   Recommendation/Default＋硬規則）——用户指示留後，設計已傾妥

- Eval suite 重寫 — 2026-12-22（用户指示全盤重做，AFK 授權）：
  ① framework：`evals/run.py`（doctor 不變式自檢：id 唯一／
  斷言 kind 已知／fixture 樹＋provider artifact 存在／prompt
  必須指向 artifact. list. grade <iteration-dir> 掃描全部
  run 目錄出 summary.json 做可對比 baseline）. 
  ② suite 3→6 條：新 fx13（場景式絕對 SxxEyy，E>200 一律
  flag——provider 係長壽 show 真集數）. fx14（第N話 CJK
  含空格／無空格變體）、fx15（EpNN 前綴＋Ep05v2 並存——
  v2＝版本重複唔係新集數，S1E5 只可以佔一個，對 flag 等你揀
  權威副本）——census 每個 scheme family 一條 judgment eval. 
  ③ 失敗→迴歸案例正式化：fx02（跨 show）／fx12（SP 虛構）
  標 covers 記明來源. ④ `test_eval_suite.py` 將 doctor 不變式
  入 pytest（CI 釘住，987 passed）. ⑤ eval 哲學入 PROJECT_RULES
  （#689：mock 放工具邊界、評最終狀態、保守比斷言行先審
  斷言／虛構比斷象行先審文檔）. 

**提案裁決（2026-12-21，AFK 授權 agent 拍板＝D20，待用户覆核）**：
- P8／P9／P11 **採納**：FX-12（SPxx-N 多 part，Bakuon!! 形）、FX-13
  （場景式 SxxEyy 絕對集數，Conan S01E1284 形）、FX-14（第N話 CJK 編號，
  Snow-Raws 形，含空格／無空格變體）、FX-15（EpNN 舊式，E-D 形，含 v2
  檔）、FX-16（tokusatsu E1.5 插集，OZC 形，含 v2 檔）——樹＋測試已建。
- P10 **外部待辦**：dmhy census 補跑（可達主機行
  `torrents/census-20261221/census.py`）。
---
---
# Part 2 — 合成 fixture 規格
Skill eval 用合成 fixture：**結構骨架由 16 個真實案例＋5 個 live census
形態（FX-12..16，D20）抽取，共 21 個 fixture**（tag 次序、
大細楷混亂、fractional token、folder 拓撲、junk token 詞表），**身份全部
虛構**. 所有 size 經 ±5% 擾動，唔係真實 byte size. 拼錯字／怪相喺唔同
位置重新生成，唔照抄真 release 嘅指紋 — 防止由特徵 size 反查出 nyaa
真實 release（repo 係 public）. 
實體化形式：`scripts/tests/fixtures/synthetic/FX-01..` 0-byte dummy 樹. 
size 唔會體現喺 dummy 檔，需要 size 嘅測試場景用本規格樹 spec 附帶. 
**0-byte 模擬世界冇 runtime** — 依賴 runtime 分辨嘅案例（`[00]` 版本、
TV/DVD cut）喺 eval 標記為「預期歧義」. 

## 2.1 身份池（全部虛構）

| 種類 | 假名 | 對應真實慣例（慣例非身份） |
|---|---|---|
| 假 group | `Kagerou-Works` | 單名 BD 組 |
| 假 group | `5³XWG-Raws` | 數字+上標+縮寫＋中文 raws 風 |
| 假 group | `TA&KME Works`／`NRZ&TA&KME` | 多組聯名逐 folder 變化 |
| 假 group | `Shizuku&NekoHouse` | 複合組名 |
| 假 group | `yukiware` | 小階隨意風 |
| 假 group | `Aozora` | collection 打包組 |
| 假 group | `HJG-Raws` | 中文方括號 tag 風 |
| 假 group | `Pudding&InuHouse` | WebRip 單集組 |
| 假 group | `Minazuki-Raws` | 顯式 SxxExx 組 |
| 假 show | 宵闇探偵・八雲 `Yoiyami Tantei Yakumo` | 一季 12 集 |
| 假 show | 消滅センソリウム `Shoumetsu Sensorium` | S2 包 |
| 假 mini | 羊的呢喃 `Merumo no Yumegoto` | 中文 mini-series 子資料夾 |
| 假 show | 天のジャカランダ `Ama no Jacaranda` | 多季長篇絕對編號 |
| 假 show | 黒猫アーカイヴ `Kuroneko Archive` | franchise 章節包 |
| 假 show | フロンティア・メロンパン `Frontier Melon Pan` | 劇場版多版本 |
| 假導演 | 神下玲子 `Kamoshita Reiko` | collection |
| 假片 | 軌道喫茶 `Orbital Café (2022)` | 4K 單片 |
| 假 show | 望月リレー `Mochiduki Relay` | 單集 |
| 假 show | 月夜のマリオネット `Tsukiyo no Marionette` | 顯式 S01Exx 一季 |
| 假 show | 幻想貓祭 `Gensou Nekosai` | 搞笑串燒型；SPs 無 descriptor 真偽混合（VCB Carnival Phantasm 慣例） |
| 假片 | 星が降る酒場 `Hoshi Furu Sakaba (2020)` | BDMV 5 碟 |

## 2.2 FX-01 — 一季包＋純數字＋具名 OVA＋[SPxx] 分類桶

```text
[Kagerou-Works] Yoiyami Tantei Yakumo [ x265-10Bit Ver. ] - TV + OVA/
  [Kagerou-Works] Yoiyami Tentei Yakumo - 01 (BD 1920x1080 x265-10Bit FLAC_QAAC).mkv  [1298455230]   ← typo 在第 1 檔
  [Kagerou-Works] Yoiyami Tantei Yakumo - 02 (BD 1920x1080 x265-10Bit FLAC_QAAC).mkv  [1210543987]
  [Kagerou-Works] Yoiyami Tantei Yakumo - 03 (BD 1920x1080 x265-10Bit Flac).mkv      [1174986103]
  ...（04–11，FLAC_QAAC／Flac 交錯，size 全部 0.9–1.4G 擾動值）...
  [Kagerou-Works] Yoiyami Tantei Yakumo - 12 END (BD 1920x1080 x265-10Bit FLAC_QAAC).mkv  [1142778320]
  [Kagerou-Works] Yoiyami Tantei Yakumo OVA - Akatsuki no Kai (BD 1920x1080 x265-10Bit FLAC_QAAC).mkv  [1136390641]
  EXTRA/[Kagerou-Works] ... [SP01] NCOP - 01 (...Flac).mkv  [104930871]
  EXTRA/[Kagerou-Works] ... [SP02] NCED - 02 (...Flac).mkv  [74931902]
  EXTRA/[Kagerou-Works] Tokuten DVD [SP00] Special Radio Drama (DVD 720x480 x265-10Bit QAAC).mkv  [95211037]
  EXTRA/[Kagerou-Works] ... [SP00] Menu - 01..09 (BD ... Flac).mkv  （9 檔，28–66MB）
  ScreenShot/01. BD.png ... 12. MKV.png
  [Kagerou-Works] ... - TV + OVA.md5
```

覆蓋：純數字 `- NN`（無 season token）；具名 OVA→S0；`END` 後綴；
大細楷交錯；`[SPxx]` 分類桶；散落 typo；EXTRA／ScreenShot／md5。

## 2.3 FX-02 — 中文標題 S2 包＋[S2] token＋外掛字幕＋offset mini-series

```text
[5³XWG-Raws][消滅センソリウム 第二季][01-24TV全集+SP][1080P][BDRip][HEVC-10bit][简繁日双语外挂][FLAC][MKV]/
  [5³XWG-Raws][Shoumetsu Sensorium S2][01][1080P][BDRip][HEVC-10bit][FLAC].mkv  [749723109]
  [5³XWG-Raws][Shoumetsu Sensorium S2][01][1080P][BDRip][HEVC-10bit][FLAC].scjp.ass  [66014]
  [5³XWG-Raws][Shoumetsu Sensorium S2][01][1080P][BDRip][HEVC-10bit][FLAC].tcjp.ass  [66042]
  ...（02–24；第 05／09／12 集 [FLACx2] variant）...
  羊的呢喃/[5³XWG-Raws][Merumo no Yumegoto S2][01][1080P][BDRip][HEVC-10bit][FLAC].mkv  [44137204]
  ...（02–12，43–55MB 級）...
  NCOP&NCED/（NCED1-2、NCOP1-2）
  PV/[PV][01..05]、menu/[menu][01..04]（小階）、Fonts/Fonts.7z、Scans/01..07.jpg
```

覆蓋：中文 torrent 標題 vs 羅馬字檔名；顯式 `[S2]`；每集外掛
`.scjp.ass`／`.tcjp.ass`；中文 mini-series folder（內容由 01 重編，
要 offset）；`FLACx2`；小階 `menu/`。

## 2.4 FX-03 — 絕對編號跨季＋fractional＋OAD token＋總集篇＋多組聯名＋獨立 movie

```text
[NRZ&TA&KME] Ama no Jacaranda/
  [TA&KME] Ama no Jacaranda [Ma10p_1080p]/
    [TA&KME] Ama no Jacaranda [01..25][Ma10p_1080p][x265_flac].mkv
    SPs/[TA&KME] Ama no Jacaranda [Chaya Gekijou 01..09][...].mkv        ← chibi pack（檔案↔TMDB 集對表判別）
  [KME] Ama no Jacaranda Season 2 [Ma10p_1080p]/
    [KME] Ama no Jacaranda [25.9][Ma10p_1080p][x265_flac].mkv             ← 場間回顧（fractional）
    [KME] Ama no Jacaranda [26..37][Ma10p_1080p][x265_flac].mkv
    SPs/（NCED／NCOP／PV）
  [TA&KME] Ama no Jacaranda Season 3 [Ma10p_1080p]/
    [TA&KME] Ama no Jacaranda [38][Ma10p_1080p][x265_flac].mkv
    [TA&KME] Ama no Jacaranda [38.5][Ma10p_1080p][x265_flac].mkv          ← fractional
    [TA&KME] Ama no Jacaranda [39..59][...].mkv
    SPs/[TA&KME] Ama no Jacaranda Season 3 [Chaya Gekijou 01..07][...].mkv
  [NRZ&TA&KME] Ama no Jacaranda OADs [Ma10p_1080p]/
    [OAD01(4.5)]、[OAD02(4.25)]、[OAD03(4.75)]、[OAD04(1.5A)]、
    [OAD05(1.5B)]、[OAD06(18.5A)]、[OAD07(18.5B)]、[OAD08(？？？)]
  [NRZ&KME] Ama no Jacaranda The Last Arc [Ma10p_1080p]/
    [NRZ&KME] Ama no Jacaranda [60..87][...].mkv
    [NRZ&KME] Ama no Jacaranda [89-91(Kanketsu-hen Zenpen)][...].mkv      ← 合成總集篇
    [NRZ&KME] Ama no Jacaranda [92-95(Kanketsu-hen Kouhen)][...].mkv
    SPs/（3DCG Making／Staff Talk／CM／NCED／NCOP／PV）
  [TA&KME] Jacaranda Movie - Hoshi no Hashi [Ma10p_1080p]/（主檔＋SPs）
```

覆蓋：絕對編號跨 6 folder；`[25.9]`／`[38.5]` fractional；OAD 插入
token（擾動後嘅值：4.5／1.5A／18.5B／？？？）；`[89-91]` 合成總集篇；
chibi pack（檔案↔TMDB 集對表判別）；逐 folder 聯名變化；獨立 movie folder。

## 2.5 FX-04 — franchise 章節包

```text
[Shizuku&NekoHouse] Kuroneko Archive/
  ... - Neko no Shou [Ma10p_1080p]/[01..12] + SPs（CM/NCED/NCOP/PV/MV/[EP03-04(On Air Ver.)]/IV01-02/Web Preview）
  ... - Mori no Shou [Ma10p_1080p]/[01..06]（prequel＝S2 前半）+ SPs（IV 約 12.1G bonus 映像、Transformation Sence 01-03）
  ... - Inu no Shou [Ma10p_1080p]/[00]（總集編回顧）+ [01..06]（S2 後半）+ SPs
  ... - Shinka no Shou [Ma10p_1080p]/[01..12]（S3）
      SPs/... - Nyakatto [01..12][...].mkv                              ← 藏整套獨立系列
      SPs/（Announcement01-12、Blu-ray CM、Game CM 01-03、NCED、NCOP01-03、PV01-06、Menu png）
  ... - Movie [Ma10p_1080p]/[01..03]（＝Mori no Shou 劇場剪輯三部曲）
      SPs/... - Movie [Nekobu01..03][...].mkv                            ← 劇場限定短片
```

覆蓋：章節→season 子範圍；一季跨兩 folder；`[00]` 回顧；SPs 藏系列；
Movie＝TV 章節劇場剪輯（重複計數決策）；Nekobu 短片；junk 詞表大全。

## 2.6 FX-05 — 多版本單 movie

```text
[yukiware] Frontier Melon Pan Gekijouban/
  [yukiware] Frontier Melon Pan [Ma10p_1080p]/（主檔 5.1G＋SPs：PV/Trailer/Menu/IV＋CDs＋Scans）
  [yukiware] Frontier Melon Pan [Ma10p_2160p]/
    ... [Ma10p_2160p_DoVi_P8.1][x265_flac].mkv  [10934217664]
    ... [Ma10p_2160p_SDR][x265_flac].mkv  [11584992256]
    SPs/... [Menu01..03][Ma10p_2160p_DoVi_P8.1][...].mkv
```

覆蓋：同片三版本（版本選擇＝用戶決策）。同 FX-06 並存理由：FX-05 係
**畫質版本抉擇**、FX-06 係**剪輯身份抉擇**（TV vs DVD cut）— 兩個唔同
決策種類，唔係重複。

## 2.7 FX-06 — 導演 collection（兩版本同片）

```text
[Aozora] 神下玲子 Kamoshita Reiko (Denji-hime,Garasu no Ame,Shuuden Aura,Neko to Denki,Tokei-jaya no Shoujo)/
  [Aozora] Denji-hime [TV x264 1920x1080 AAC Sub(GB,BIG5,EN)].mkv  [847321542]
  [Aozora] Denji-hime [DVD x264 680x480 AC3(JP,EN) Sub(GB,BIG5,JP,EN)].mkv  [548301906]
  [Aozora] Garasu no Ame [BD x264 1920x1080 DTS(5.1ch) Sub(BIG5,GB,JP)].mkv  [5429601721]
  [Aozora] Neko to Denki [DVD 640×480 DivX AC3 Sub(GB,BIG5,EN)].mkv  [176984021]
  [Aozora] Shuuden Aura [BD x264 1920x1080 DTS(5.1ch,JP,EN) Sub(BIG5,GB,EN,JP)].mkv  [4210677640]
  [Aozora] Tokei-jaya no Shoujo [BD x264 1920x1080 AC3(5. 1ch) Sub(BIG5,GB,en,jp)].mkv  [4062389904]
```

覆蓋：一 torrent 多 movie；同片兩 cut（runtime 分，0-byte 世界＝預期歧義）；
5 分鐘短片收錄抉擇；`5. 1ch` 空格怪相。

## 2.8 FX-07 — hash 名 4K 單片＋外掛字幕

```text
（torrent 檔名＝hash）
  [HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][中英外挂][FLAC][MKV]/
    [HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][FLAC].mkv  [4932741885]
    [HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][FLAC].ass  [241013]
```

## 2.9 FX-08 — 單集 WebRip（A11／M20）

```text
[Pudding&InuHouse] Mochiduki Relay - 11 [WebRip 1080p HEVC-10bit AAC ASS].mkv  （單檔 torrent）
```

覆蓋：單集＝部分季；`- 11` 係集數唔係 movie。矩陣 M20（Manual）。

## 2.10 FX-09 — BDMV raw disc

```text
Hoshi Furu Sakaba (2020) [BDMV]/
  DISC1/BDMV/STREAM/00000.m2ts [22884366080] ... 00033.m2ts（細檔）
  DISC1/BDMV/{PLAYLIST,CLIPINF,index.bdmv,MovieObject.bdmv,BACKUP}、CERTIFICATE/
  DISC2/（同構，無大檔）
  DISC3/BDMV/STREAM/00000.m2ts [23986053120]、00001.m2ts [20462839552] ...
  DISC4/BDMV/STREAM/00000.m2ts [23548386304]、00001.m2ts [13521371648] ...
  DISC5/（同構，無大檔）
```

## 2.11 FX-10 — 顯式 SxxExx 一季（高信心 baseline）

```text
[BDrip] Tsukiyo no Marionette S01 [Minazuki-Raws]/
  Tsukiyo no Marionette 2018 S01E01-[1080p][BDRIP][x265.AAC].mkv  [541325038]
  ...（E02–E13，全部 460–580MB 擾動值，命名格式完全一致）...
```

覆蓋：逐檔顯式 `S01Exx` — 唯一「零查證高信心」scheme，eval 嘅對照組。

## 2.11.1 FX-11 — SPs 無 descriptor 真偽混合（VCB Carnival Phantasm 型；D16）

```text
[Aozora] Gensou Nekosai [Ma10p_1080p]/
  [Aozora] Gensou Nekosai [01..10][Ma10p_1080p][x265_flac_aac].mkv       （～600MB 級擾動值）
  [Aozora] Gensou Nekosai [EX Stage 01][Ma10p_1080p][x265_flac].mkv
  [Aozora] Gensou Nekosai [EX Stage 02][Ma10p_1080p][x265_flac].mkv
  [Aozora] Gensou Nekosai [Neko/Prototype][Ma10p_1080p][x265_flac].mkv
  [Aozora] Gensou Nekosai [Festival Stage][Ma10p_1080p][x265_flac].mkv     ← root 具名檔＝三段合併（粒度衝突 case）
  SPs/[Aozora] Gensou Nekosai [CM01..08][...].mkv                          ← junk token
  SPs/[Aozora] Gensou Nekosai [Menu01..02][...].mkv                        ← junk token
  SPs/[Aozora] Gensou Nekosai [NCOP][...].mkv ／ [NCED][...].mkv           ← junk token
  SPs/[Aozora] Gensou Nekosai [PV01..03][...].mkv                          ← junk token
  SPs/[Aozora] Gensou Nekosai [SP01][Ma10p_1080p][x265_flac].mkv  [341972851]
  SPs/[Aozora] Gensou Nekosai [SP02][Ma10p_1080p][x265_flac].mkv  [292410231]
  SPs/[Aozora] Gensou Nekosai [SP03][Ma10p_1080p][x265_flac].mkv  [110683746]
  CDs/（2–3 張 flac＋Scans）、readme.txt
```

覆蓋：`[SPxx]` 冇 descriptor 家族② — SP01/SP03 有敘事、SP02＝commentary
型（真偽混合，外部證據對應 ACGRip／Tenrai 實證）；同 folder junk 靠
自己 token 判；root 具名檔三段合併粒度衝突。0-byte 世界 SP02
commentary 判定＝預期歧義（runtime 依賴，同 §2.13 政策）。

## 2.11.2 FX-12 — SPxx-N 多 part 特集（VCB Bakuon!! 型；D20 census）

```text
[Kagerou-Works] Kagami no Sekai [Ma10p_1080p]/
  [01..12] 主集
  SPs/[SP01-1]／[SP01-2]        ← 一集拆兩 part（Ilya's Castle 同款）
  SPs/[SP02]                    ← bare 冇 descriptor（家族②）
  SPs/Menu01／NCOP／PV01-02     ← junk token
  CDs／Scans
```

覆蓋：`[SPxx-N]` 多 part 映射（episode_end 或兩 entry＋粒度衝突 flag）。

## 2.11.3 FX-13 — 場景式 SxxEyy 絕對集數（Conan S01E1284 型；D20 census）

```text
Meitantei Kagami S01E1284..1287 [1080p][CR WEB-DL][AAC].mkv（4 單集）
```

覆蓋：SxxEyy＋E>200 → §1.1 規則「一律 flag 逐項審，唔直接映射」；
單集 WEB-DL batch 形態。

## 2.11.4 FX-14 — 第N話 CJK 編號（Snow-Raws 型；D20 census）

```text
[Yuki-Raws] Kagami no Tabi 第01話..第12話 (BD ...).mkv
  變體：`第 05 話`（帶空格）、`第10話(`（無空格）— 用戶庫實證變體
```

覆蓋：CJK 編號 regex `第\s*(\d{1,3})\s*[話话集]`＋兩個 live 變體。

## 2.11.5 FX-15 — EpNN 前綴舊式（Exiled-Destiny 型；D20 census）

```text
[Kagamisub]_Kagami_no_Yuki_Ep01..12_[720p]_(CRC).mkv
  變體：Ep05v2 與 Ep05 並存
```

覆蓋：EpNN＝供給面最大 scheme（20,146 檔）；CRC 括號；v2 版本檔。

## 2.11.6 FX-16 — tokusatsu E1.5 插集（OZC BD box 型；D20 census）

```text
Kagami Rider Zio Complementation Project/
  E01..E12 主集＋E01.5／E02.5[v2]／E03.5 插集（.5＝場間特集→S0 候選）
```

覆蓋：`E NN(.5)` 插集常規＋v2 標記。

## 2.12 覆蓋矩陣（由樹重生）

| 結構特徵 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 純數字 root | ● | | | | | | | | | | ● | | | | |
| 顯式 SxxExx（逐檔） | | | | | | | | | | ● | | | | | |
| 顯式 [S2] 標題 token | | ● | | | | | | | | | | | | | |
| 絕對編號跨 folder | | | ● | | | | | | | | | | | | |
| 章節→season 子範圍／一季跨兩 folder | | | | ● | | | | | | | | | | | |
| `[00]` 回顧 | | | | ● | | | | | | | | | | | |
| 具名 OVA | ● | | | | | | | | | | | | | | |
| fractional NN.9/.5 | | | ● | | | | | | | | | | | | |
| OAD 插入 token | | | ● | | | | | | | | | | | | |
| 合成總集篇 | | | ● | | | | | | | | | | | | |
| offset mini-series（中文 folder） | | ● | | | | | | | | | | | | | |
| SPs 藏獨立系列 | | | | ● | | | | | | | | | | | |
| `[SPxx]` 分類桶 | ● | | | | | | | | | | | | | | |
| `[SPxx]` 無 descriptor 真偽混合 | | | | | | | | | | | ● | | | | |
| junk token 詞表 | ● | ● | ● | ● | ● | | | | | | ● | | | | |
| 多組聯名 | | | ● | | | | | | | | | | | | |
| 外掛字幕 sidecar | | ● | | | | | ● | | | | | | | | |
| movie＝TV 劇場剪輯 | | | | ● | | | | | | | | | | | |
| 獨立 movie folder | | | ● | | | | | | | | | | | | |
| 多版本（畫質） | | | | | ● | | | | | | | | | | |
| 多版本（剪輯） | | | | | | ● | | | | | | | | | |
| 導演 collection | | | | | | ● | | | | | | | | | |
| hash 名／無年份 | | | | | | | ● | | | | | | | | |
| 單集 partial | | | | | | | | ● | | | | | | | |
| BDMV raw disc | | | | | | | | | ● | | | | | | |
| 大細楷／typo 混亂 | ● | | | | | | | | | | | | | | |
| SPxx-N 多 part | | | | | | | | | | | | ● | | | | || SxxEyy 絕對（E>200） | | | | | | | | | | | | | ● | | | || 第N話 CJK（含空格變體） | | | | | | | | | | | | | | ● | | || EpNN 前綴（含 v2 檔） | | | | | | | | | | | | | | | ● | || E NN(.5) 插集（含 v2） | | | | | | | | | | | | | | | | ● |
## 2.13 已知覆蓋缺口（明記）

- A4 on-air／未完結季：樹狀 fixture 表達唔到（時間性狀態），用 Notion
  row＋qBit 狀態模擬，另議
- A9 淨 extras／字幕冇主影片（M19）：未整 fixture — 加一個 20 檔內細 fixture
  屬低成本，留下一批
- 上標 group 慣例僅 FX-02 一例
- runtime 依賴判定（`[00]` 版本、TV/DVD cut、USJ 類插入）喺 0-byte 世界
  一律「預期歧義」，eval 要容許 ambiguous 判定為正確答案
- **embedded-sub 命名 tag**（`SRTx2`／`内嵌`／`Sub(...)` 一族，如
  LoliHouse `[AAC SRTx2]`）未入 fixture — 下一批補一個檔案級例子
