# media-curator 參考文件地圖

呢個目錄嘅唯一入口。新 session／新 agent 由呢度揀路。

## 接手讀取次序

1. `analysis.md` — 結構識別指令（Part 1）＋判定矩陣 M01–M20（Part 2）。
2. `workflow.md` — 流程行為：狀態表、流程圖、服務契約、deploy 語義。
3. `formats.md` — 數據形狀：路徑詞彙、job file、episode map、media layout。
4. Runtime memory `<runtime_root>/.media-curator/CONTEXT.md` — 唔喺 repo；
   `init` 種骨架（`STATUS: template` marker），agent 行 init 時填，
   SKILL.md 載維護規則。
5. `init.md` — init 完全擁有者：CLI vs agent 責任表、逐 check 補救、
   填 CONTEXT.md 流程。SKILL.md 指針指住，行 init 前必讀。

## 檔案角色

| 檔案 | 語言 | Lifecycle | 內容 |
|---|---|---|---|
| `formats.md` | EN | 凍結契約（改動連 CLI 批次） | 路徑詞彙＋job schema＋episode-map＋media layout |
| `workflow.md` | EN（流程圖節中文） | 凍結契約（同上） | 狀態↔stage↔task＋參與者／流程圖／入口出口＋qBit／Notion／Jellyfin 服務契約＋deploy 語義＋案例摘要 |
| `analysis.md` | zh | 決策知識（已拍板，agent 執行用） | 編號 scheme／特集 taxonomy／匹配階梯／junk 詞表／TMDB 陷阱＋16 案例附錄；判定矩陣 M01–M20 |
| `init.md` | EN | 凍結契約（改動連 CLI 批次） | init 完全擁有者：CLI vs agent 責任表＋逐 check 補救＋CONTEXT.md 填寫流程＋init stop conditions |

## 語言政策

- 凍結契約：英文（CLI 面向、agent 讀）。
- 決策知識：中文（用戶讀）。
- 合併時保留原有語言。

## 維護規則

- 新決定直接落 code＋對應契約檔，落實後同步 `analysis.md`；決策歷史由
  git commit 記錄承擔。
- 契約檔唔單獨漂移 — 同 CLI 批次一齊改。
- 每個概念一個擁有者：數據形狀喺 formats、行為喺 workflow、判定喺
  analysis。唔准兩處重複。
- 已合併移除：flowchart.md、notion-schema.md（入 workflow／formats 時代
  版本）、path-contract.md、job.md、episode-map.md、jellyfin-naming.md、
  api.md、deployment.md（今輪入 formats/workflow）、scenario-matrix.md、
  torrent-structure.md（入 analysis）、scenario-review.md、fixtures.md、
  status.md（2026-12-29：決策 ledger 完成使命，歷史由 git 承擔）、
  media-curator-handoff-18dec.md（過期）。
