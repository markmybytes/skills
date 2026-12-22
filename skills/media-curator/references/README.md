# media-curator 參考文件地圖

呢個目錄嘅唯一入口。新 session／新 agent 由呢度揀路。

## 接手讀取次序

1. **`status.md`** — 現狀唯一權威：開頭有「快速拾取」段（規則住邊、
   實作狀態標記、下一步）；決定 D1–D23、提案 P1–P7（全採納）＋P8/P9/P11（D20 agent 拍板）、
   Q1–Q10 拍板記錄、hardening H1–H8、待辦批次、fixture 規格。做任何嘢
   之前先讀佢。
2. `analysis.md` — 結構識別指令（Part 1）＋判定矩陣 M01–M20（Part 2）。
3. `workflow.md` — 流程行為：狀態表、流程圖、服務契約、deploy 語義。
4. `formats.md` — 數據形狀：路徑詞彙、job file、episode map、media layout。
5. Runtime memory `<job_root>/.media-curator/CONTEXT.md` — 唔喺 repo；
   `init` 種骨架（`STATUS: template` marker），agent 行 init 時填，
   SKILL.md 載維護規則。
6. `init.md` — init 完全擁有者：CLI vs agent 責任表、逐 check 補救、
   填 CONTEXT.md 流程。SKILL.md 指針指住，行 init 前必讀。

## 檔案角色

| 檔案 | 語言 | Lifecycle | 內容 |
|---|---|---|---|
| `formats.md` | EN | 凍結契約（改動連 CLI 批次） | 路徑詞彙＋job schema＋episode-map＋media layout |
| `workflow.md` | EN（流程圖節中文） | 凍結契約（同上；未實裝項標〔CLI 待辦〕） | 狀態↔stage↔task＋參與者／流程圖／入口出口＋qBit／Notion／TMM／Jellyfin 服務契約＋deploy 語義＋案例摘要 |
| `analysis.md` | zh | 決策知識（已拍板，agent 執行用） | 編號 scheme／特集 taxonomy／匹配階梯／junk 詞表／TMDB 陷阱＋16 案例附錄；判定矩陣 M01–M20 |
| `status.md` | zh | 進行中記錄（living log） | 決定／提案／開放問題／背景事實／待辦＋合成 fixture 規格（FX-01–16） |
| `init.md` | EN | 凍結契約（改動連 CLI 批次） | init 完全擁有者：CLI vs agent 責任表＋逐 check 補救＋CONTEXT.md 填寫流程＋init stop conditions |

## 語言政策

- 凍結契約：英文（CLI 面向、agent 讀）。
- 決策知識／進行中記錄：中文（用戶讀）。
- 合併時保留原有語言。

## 維護規則

- 新決定入 `status.md` 決定表；落實後同步 `analysis.md`。
- 契約檔唔單獨漂移 — 同 CLI 批次一齊改。
- 每個概念一個擁有者：數據形狀喺 formats、行為喺 workflow、判定喺
  analysis、決策歷史喺 status。唔准兩處重複。
- 已合併移除：flowchart.md、notion-schema.md（入 workflow／formats 時代
  版本）、path-contract.md、job.md、episode-map.md、jellyfin-naming.md、
  api.md、deployment.md（今輪入 formats/workflow）、scenario-matrix.md、
  torrent-structure.md（入 analysis）、scenario-review.md、fixtures.md
  （入 status）、media-curator-handoff-18dec.md（過期）。
