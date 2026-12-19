# 合成 fixture 設計（v2）

Skill eval 用合成 fixture：**結構骨架由 15 個真實案例抽取**（tag 次序、
大細楷混亂、fractional token、folder 拓撲、junk token 詞表），**身份全部
虛構**。v2 修訂（回應 oracle review C1）：所有 size 經 ±5% 擾動，唔係
真實 byte size；拼錯字／怪相喺唔同位置重新生成，唔照抄真 release 嘅
指紋 — 防止由特徵 size 反查出 nyaa 真實 release（repo 係 public）。

實體化形式：`tests/fixtures/synthetic/FX-01..` 0-byte dummy 樹；
size 唔會體現喺 dummy 檔，需要 size 嘅測試場景用本文件樹 spec 附帶。
**0-byte 模擬世界冇 runtime** — 依賴 runtime 分辨嘅案例（`[00]` 版本、
TV/DVD cut）喺 eval 標記為「預期歧義」。

## 身份池（全部虛構）

| 類型 | 假名 | 對應真實慣例（慣例非身份） |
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
| 假片 | 星が降る酒場 `Hoshi Furu Sakaba (2020)` | BDMV 5 碟 |

## FX-01 — 一季包＋純數字＋具名 OVA＋[SPxx] 類型桶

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
大細楷交錯；`[SPxx]` 類型桶；散落 typo；EXTRA／ScreenShot／md5。

## FX-02 — 中文標題 S2 包＋[S2] token＋外掛字幕＋offset mini-series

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

## FX-03 — 絕對編號跨季＋fractional＋OAD token＋總集篇＋多組聯名＋獨立電影

```text
[NRZ&TA&KME] Ama no Jacaranda/
  [TA&KME] Ama no Jacaranda [Ma10p_1080p]/
    [TA&KME] Ama no Jacaranda [01..25][Ma10p_1080p][x265_flac].mkv
    SPs/[TA&KME] Ama no Jacaranda [Chaya Gekijou 01..09][...].mkv        ← chibi 逐日（粒度衝突）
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
    [NRZ&TA&KME] Ama no Jacaranda [OAD01(4.5)][...].mkv
    [OAD02(4.25)]、[OAD03(4.75)]、[OAD04(1.5A)]、[OAD05(1.5B)]、
    [OAD06(18.5A)]、[OAD07(18.5B)]、[OAD08(？？？)]
  [NRZ&KME] Ama no Jacaranda The Last Arc [Ma10p_1080p]/
    [NRZ&KME] Ama no Jacaranda [60..87][...].mkv
    [NRZ&KME] Ama no Jacaranda [89-91(Kanketsu-hen Zenpen)][...].mkv      ← 合成總集篇
    [NRZ&KME] Ama no Jacaranda [92-95(Kanketsu-hen Kouhen)][...].mkv
    SPs/（3DCG Making／Staff Talk／CM／NCED／NCOP／PV）
  [TA&KME] Jacaranda Movie - Hoshi no Hashi [Ma10p_1080p]/（主檔＋SPs）
```

覆蓋：絕對編號跨 6 folder；`[25.9]`／`[38.5]` fractional（補 M1）；
OAD 插入 token（擾動後嘅值：4.5／1.5A／18.5B／？？？）；`[89-91]`
合成總集篇；chibi 粒度衝突；逐 folder 聯名變化；獨立電影 folder。

## FX-04 — franchise 章節包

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

## FX-05 — 多版本單電影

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
決策類型，唔係重複。

## FX-06 — 導演 collection（兩版本同片）

```text
[Aozora] 神下玲子 Kamoshita Reiko (Denji-hime,Garasu no Ame,Shuuden Aura,Neko to Denki,Tokei-jaya no Shoujo)/
  [Aozora] Denji-hime [TV x264 1920x1080 AAC Sub(GB,BIG5,EN)].mkv  [847321542]
  [Aozora] Denji-hime [DVD x264 680x480 AC3(JP,EN) Sub(GB,BIG5,JP,EN)].mkv  [548301906]
  [Aozora] Garasu no Ame [BD x264 1920x1080 DTS(5.1ch) Sub(BIG5,GB,JP)].mkv  [5429601721]
  [Aozora] Neko to Denki [DVD 640×480 DivX AC3 Sub(GB,BIG5,EN)].mkv  [176984021]
  [Aozora] Shuuden Aura [BD x264 1920x1080 DTS(5.1ch,JP,EN) Sub(BIG5,GB,EN,JP)].mkv  [4210677640]
  [Aozora] Tokei-jaya no Shoujo [BD x264 1920x1080 AC3(5. 1ch) Sub(BIG5,GB,en,jp)].mkv  [4062389904]
```

覆蓋：一 torrent 多電影；同片兩 cut（runtime 分，0-byte 世界＝預期歧義）；
5 分鐘短片收錄抉擇；`5. 1ch` 空格怪相。

## FX-07 — hash 名 4K 單片＋外掛字幕

```text
（torrent 檔名＝hash）
  [HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][中英外挂][FLAC][MKV]/
    [HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][FLAC].mkv  [4932741885]
    [HJG-Raws][4K_HDR][軌道喫茶][2160P][BDRip][HEVC-10bit][FLAC].ass  [241013]
```

## FX-08 — 單集 WebRip（T1／A10 家族）

```text
[Pudding&InuHouse] Mochiduki Relay - 11 [WebRip 1080p HEVC-10bit AAC ASS].mkv  （單檔 torrent）
```

覆蓋：單集＝部分季；`- 11` 係集數唔係電影。矩陣 M20（Manual）。

## FX-09 — BDMV raw disc

```text
Hoshi Furu Sakaba (2020) [BDMV]/
  DISC1/BDMV/STREAM/00000.m2ts [22884366080] ... 00033.m2ts（細檔）
  DISC1/BDMV/{PLAYLIST,CLIPINF,index.bdmv,MovieObject.bdmv,BACKUP}、CERTIFICATE/
  DISC2/（同構，無大檔）
  DISC3/BDMV/STREAM/00000.m2ts [23986053120]、00001.m2ts [20462839552] ...
  DISC4/BDMV/STREAM/00000.m2ts [23548386304]、00001.m2ts [13521371648] ...
  DISC5/（同構，無大檔）
```

## FX-10 — 顯式 SxxExx 一季（高信心 baseline）

```text
[BDrip] Tsukiyo no Marionette S01 [Minazuki-Raws]/
  Tsukiyo no Marionette 2018 S01E01-[1080p][BDRIP][x265.AAC].mkv  [541325038]
  ...（E02–E13，全部 460–580MB 擾動值，命名格式完全一致）...
```

覆蓋：逐檔顯式 `S01Exx` — 唯一「零查證高信心」scheme，eval 嘅對照組。

## 覆蓋矩陣（由樹重生，v2）

| 結構特徵 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| 純數字 root | ● | | | | | | | | | |
| 顯式 SxxExx（逐檔） | | | | | | | | | | ● |
| 顯式 [S2] 標題 token | | ● | | | | | | | | |
| 絕對編號跨 folder | | | ● | | | | | | | |
| 章節→season 子範圍／一季跨兩 folder | | | | ● | | | | | | |
| `[00]` 回顧 | | | | ● | | | | | | |
| 具名 OVA | ● | | | | | | | | | |
| fractional NN.9/.5 | | | ● | | | | | | | |
| OAD 插入 token | | | ● | | | | | | | |
| 合成總集篇 | | | ● | | | | | | | |
| offset mini-series（中文 folder） | | ● | | | | | | | | |
| SPs 藏獨立系列 | | | | ● | | | | | | |
| `[SPxx]` 類型桶 | ● | | | | | | | | | |
| junk token 詞表 | ● | ● | ● | ● | ● | | | | | |
| 多組聯名 | | | ● | | | | | | | |
| 外掛字幕 sidecar | | ● | | | | | ● | | | |
| 電影＝TV 劇場剪輯 | | | | ● | | | | | | |
| 獨立電影 folder | | | ● | | | | | | | |
| 多版本（畫質） | | | | | ● | | | | | |
| 多版本（剪輯） | | | | | | ● | | | | |
| 導演 collection | | | | | | ● | | | | |
| hash 名／無年份 | | | | | | | ● | | | |
| 單集 partial | | | | | | | | ● | | |
| BDMV raw disc | | | | | | | | | ● | |
| 大細楷／typo 混亂 | ● | | | | | | | | | |

## 已知覆蓋缺口（明記）

- A4 on-air／未完結季：樹狀 fixture 表達唔到（時間性狀態），用 Notion
  row＋qBit 狀態模擬，另議
- A9 淨 extras／字幕冇主影片（M19）：未整 fixture — 加一個 20 檔內細 fixture
  屬低成本，留下一批
- 上標 group 慣例僅 FX-02 一例
- runtime 依賴判定（`[00]` 版本、TV/DVD cut、USJ 類插入）喺 0-byte 世界
  一律「預期歧義」，eval 要容許 ambiguous 判定為正確答案
