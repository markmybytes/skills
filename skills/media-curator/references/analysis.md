# Case analysis: structure recognition × decision matrix

Only source of agent judgment knowledge. Two parts, one chain: **Part 1** identifies metadata from the torrent file tree (episodes/seasons/specials). **Part 2** looks up the decision matrix on the identification result and decides the path. Data shapes (paths/job/episode-map/naming) live in `formats.md`. Pipeline behavior (status/services/deploy semantics) live in `workflow.md`.

Reference convention: each matrix row carries an **M number** (M01–M22). A-axis normalization A1–A11 (A10 is qBit partial file selection, A11 is a single episode or partial season range). T1–T7 are user-language aliases for the A axis.

**Contents**

- 1.0 Iron rules
- 1.1 Numbering scheme classification (empirical full set)
- 1.2 Special placement taxonomy (all empirical)
- 1.3 TMDB model traps
- 1.4 Non-standard content structures (Stop/Manual family)
- 1.5 Specials → S0EXX matching instruction set
- 1.6 Agent flow
- 1.7 16-torrent empirical result table
  - 1.7.1 Coverage matrix (live census)
- 2.1 Axes
- 2.2 Decisions
- 2.3 Matrix (grouped by case nature)
- 2.4 Agent checks (every time, before deploy planning)
- 2.5 Replace approval
- 2.6 Detailed rules
- 2.7 Done condition (all cases with execution)

---

# Part 1 — Torrent structure recognition instructions

This part defines **how the agent identifies metadata from the torrent file tree**. It does not define deploy decisions.

## 1.0 Iron rules

1. **Release group tag is not identity**: strip every `[...]` bracket tag before identification. One torrent may use different groups in different folders (AoT: five folders, five combinations).
2. **Folder-name season does not equal TMDB season**: `The Final Season` = TMDB S4. Inside the S4 folder, `[88-90]`/`[91-94]` are S0 specials. Always match against TMDB.
3. **Filename numbering is fact. TMDB is the ruling.** Inconsistent numbering schemes are normal, not an exception.
4. **Episode-count table check (scope limited)**: folder video count matching the TMDB season episode count counts as high confidence. A mismatch needs an agent-side explanation (absolute numbering, mixed specials). **Never report a gap to the user**: model has a pack with no entry = release-group choice, intent is unknowable. Visibility belongs to the neutral coverage summary in mapping approval. Match only within the coverage the torrent self-claims (from A-axis classification). A single-season pack never gets a false gap report for absent other seasons.

## 1.1 Numbering scheme classification (empirical full set)

| Scheme | Example | Handling |
|---|---|---|
| Explicit `SxxExx` | Kamisama `S01E01` | Direct map, high confidence |
| Root bare digits `NN` / `- NN` | Hoshikuzu `[01]`, Saijo ` 01`, Shigatsu `- 01` | No season token: infer season from torrent title + episode count vs TMDB S1 |
| **Absolute continuous numbering across folders** | AoT `[01]–[94]`, TenSura `[01]–[72]` | Do not reset per folder. Build one absolute→(season,episode) global map (AoT 1–25→S1, 26–37→S2, 38–59→S3, 60–87→S4) |
| **Fractional numbering `NN.5` / `NN.9`** | TenSura `[24.9]`, `[36.5]` | Inter-scene recap/side-story special → TMDB S0, not in the main season |
| Subfolder restarts at 01 | 猫猫的呢喃 `[01]–[24]` | Needs offset: S2 minis = official episodes 25–48 → S0E25–46 + E49–50 (**skip** USJ special E47–48) |
| **Arc folder (franchise pack)** | YuYuYu `Washio Sumi`/`Yuusha`/`Dai Mankai` | Arc name ↔ TMDB season name table + per-folder count check (6/6/12) → bare digits inside the arc map to the season sub-range (Washio=S2E1–6, Yuusha=S2E7–12. One season can span two folders) |
| Named OVA/OAD file | Shigatsu `OVA - Moments`, Kyoukai `00 OVA`, AoT `OAD01(3.5)` | Match the TMDB S0 title table. `(3.5)`/`(0.5A)` are insertion-position hints |
| Release-defined `[SPxx]` tag | Two real packs used `[SP00]–[SP04]` and `SPs/[SP01]–[SP03]` respectively | **The tag itself has zero semantics. Never map SPxx→S0Exx.** Two family semantics in §1.1.1 |
| **`[SPxx-N]` multi-part special** | Bakuon!! `SP01-1` | One episode split into two files: episode_end or two entries. Flag the granularity conflict |
| **`EpNN` / `ENN` prefix** | `_Ep09_Subbed`, `E01` | Same rule as bare NN: infer season from title. Number after Ep = episode |
| **`E NN(.5)` inserted episode** | tokusatsu pack `E01.5 'What's in the name'` (BD box normal insert) | .5 = inter-scene special → S0 candidate. Match the TMDB S0 title table |
| **`#NNN` hash number** | `#078` | Same as absolute continuous numbering rule |
| **`第N話` CJK numbering** | `第11話`, `第 05 話` (with spaces), `第02話(` (no space), seen across several groups' packs | Regex `第\s*(\d{1,3})\s*[話话集]`. Same bare-NN season inference rule |
| **Scene-style SxxEyy absolute episode** | Conan `S01E1284`, Fanren `S05E205` | **E>200 always flags per-item review. Never direct-map** |
| **`- NN (per-season reset)`** | `第02話` resets each season (Oreimo S2) | Same as bare NN: title + folder infer the season |
| **Season claim vs file-number mismatch (general rule)** | The torrent name or root folder may claim the season (`Season N`, `S<N>`, `XXX S2/EP12-24`). File-name episode numbers follow whatever scheme the group chose: per-season, cumulative across the show, or provider-collapsed. The tokens do not reliably mean "season" and "episode". One multi-season collection torrent holds a `[Season 3]` folder with `[38]`–`[52]`, cumulative across seasons (S1=25 + S2=12 → `[38]` = S3E01) | **Alert rule**: file numbers that do not start at EP1 relative to the claimed season are an alert. So is any claim that tells a different story than the numbers. Do not guess. Consult the TMDB episode list (and Wikipedia) to reconcile before mapping. Identity = (season claim, number scheme) + provider cross-check. The alert means investigate, not stop. After provider reconciliation, an alert resolves either way: the numbers explain against the claimed season (offset, absolute, or collapsed) → map normally. Reconciliation fails → flag → ask. The absolute-numbering families above are pre-reconciled patterns, not alerts: the folder/arc structure explains the numbers by construction. |

### 1.1.1 `[SPxx]` two-family semantics

SP number is never a TMDB special number. Never map directly to S0Exx. Two empirical families:

| Family | Evidence | Structure | Handling |
|---|---|---|---|
| ① `[SPxx]` + descriptor token | 四月謊言 pack: `[SP00]`=Menu/Tokuten, `[SP01]`=NCOP, `[SP02]`=NCED, `[SP03]`=Bonus CD, `[SP04]`=BD Scans | SP number = group-defined **bonus category** index. Identity signal is the descriptor (Menu/NCOP/NCED/CD/Scan) | Descriptor goes to the junk word list, whole group is junk. Real specials (OVA - Moments→S0E1) carry no SP tag instead |
| ② `[SPxx]` with no descriptor | Carnival Phantasm: `SPs/[SP01]` 342MB, `[SP02]` 293MB, `[SP03]` 111MB. Filename gives zero clue beyond the SP number | SP number = group ordering of **unnamed bonus content**, genuine and fake mixed | Each file enters the §1.2 three-category process. Junk in the same folder (CM/Menu/NCOP/NCED/PV) follows token rules |

Carnival Phantasm (tv/43295) external evidence: a subtitler only translated SP01/SP03 (they have narrative content). SP02 is commentary with no new footage. TMDB S0 has six entries (E1 Ilya's Castle, E2 EX Season, E3 EX Akiba, E4 Fate/Prototype, E5 HibiChika, E6 Ep5 Commentary). An external remux note points out that the pack split Ilya's Castle into two parts. → Pin the three SP file identities item by item with the §1.5 signal ladder. Granularity conflicts (Ilya's Castle split, `[Special Season]` = Koha-Ace + HibiChika + Date-hen three-segment merge) never auto-merge. Flag to the user.

## 1.2 Special placement taxonomy (all empirical)

1. **Dedicated top-level folder**: `OADs/` (AoT), `OAD Series/` + `Coleus no Yume/` (TenSura), `SPs/` (a common top-level folder) → map to TMDB S0.
2. **Fractional file inside a season folder**: `[24.5]` family → S0 (see table above).
3. **Mixed into root**: Kyoukai `00 OVA`, ep13 (TMDB S0E1). Shigatsu OVA.
4. **Chinese-named mini-series folder**: `猫猫的呢喃` — folder name is not the show name. Files inside use romaji (`Maomao no Hitorigoto S2`).
5. **Movie with its own top-level folder**: `Guren no Kizuna` → **standalone TMDB movie 876792**, never S0.
6. **SPs holding an entire standalone short series**: Churutto `[01]–[12]` inside `Dai Mankai/SPs` — TMDB standalone series (tv/117786). Mother show S0 also has duplicate listings (E8–19). Pick one side. Never enter both. **Junk prefilter never blanket-kills SPs**.
7. **`[00]` recap file**: `Yuusha no Shou [00]` = S1 compilation "ひだまり" → S0E7 (2021 47-minute version → S0E20, runtime separates them). Episode 0 files enter specials screening. Never skip.
8. **A movie inside a movie pack can be a theatrical cut of TV episodes**: YuYuYu trilogy = another cut of the same story as S2 E1–6. Check content overlap to avoid double-counting with the TV episodes.
9. **`[SPxx]` with no descriptor, genuine and fake mixed**: Carnival Phantasm `SPs/[SP01]–[SP03]` — folder CM/Menu/NCOP/PV judged junk by token. The three SPxx files carry no token. SP01/SP03 have narrative content, SP02 is commentary-type → per-file three-category classification. Junk prefilter never blanket-kills SPxx (§1.1.1 family ②).

**Junk criteria (not in the episode table)**: NCOP/NCED/PV/CM/Menu/`Non Telop`/Commentary/Making. Add: Bonus/Creditless/Image/Karaoke/Next/Preview/Spot/Trailer/Yokoku/未収録/**IV** (interview video)/Teaser/MV/DigestNN/DramaNN/`MenuNN_N` sub-index/`EPxx_NCED` compound token. **Decision basis = whether TMDB S0 lists it**: Hoshikuzu, Saijo, Welsh & Shedar have TMDB S0 404 → every non-main-season video in these torrents is junk. **Trap**: do not auto-merge when granularity differs. Evidence: these packs already bundle per BD release. AoT Chimichara Theater 9 files equal the TMDB S0 chibi 9 episodes. The S3/TFS batch is the same. Real conflict appears only when source packaging differs from the catalog → flag to the user, no auto-merge.

### Special content identity three-category classification (generic process)

Every non-junk item inside a specials folder (`SPs`/`Specials`/`OADs`/`[SPxx]`/loose root files) needs identity classification. **Never stuff it into `Season 00` from the folder name alone** — SPs can hold movies, standalone short series, or mother-show specials. All three are empirically attested.

**Priority: the three-way TMDB lookup always outranks the runtime tier. A TMDB S0 listing beats the 45-minute movie lean. Runtime only separates candidates the listing leaves tied.**

1. **TMDB three-way table lookup**: Does this content have a mother-show S0 listing? Does it have its own TV id? Does it have a movie id? Query all three. Never treat S0 as the default answer.
2. **Runtime tier (supporting)**: 2–5 min → webisode/mini (mostly mother-show S0). ~24 min → special/recap (S0 or standalone). 45 min+ → feature length, leans movie entry.
3. **Double-listing trap**: same content has TMDB listings on both sides (e.g. Churutto = tv/117786 S1 + mother-show S0E8–19. 药屋 USJ ONA has its own MAL id but TMDB only lists it in S0) → pick one place, never enter both.
4. **User pinned preference**: shorts with their own series identity (Churutto type) → standalone series. Movies inside SPs with their own TMDB movie id → movie entry — the lookup decides, not runtime, not `Season 00`.
5. **In-library NFO is cross-check reference only**: not an answer source. The model answer always comes from external sources (TMDB season page/broadcast table). An in-library NFO matching the external conclusion counts as verification.
6. Three-way evidence conflict or gap → stop, ask the user.

## 1.3 TMDB model traps

- **Absolute numbering as one Season**: 药屋 S2 is not TMDB Season 2 (404). The standard model is S1 with 72 episodes. S2 broadcast episodes = S1E25–48. Season splitting exists only in episode groups.
- **Single-season collapse example**: TMDB tv/220542 (薬師少女の獨語 / Kusuriya no Hitorigoto) lists ONE season with EP01–72. Real-world release structure is 3 cours/seasons. zh.wikipedia follows the real structure (https://zh.wikipedia.org/wiki/藥師少女的獨語_(動畫), https://www.themoviedb.org/tv/220542/seasons). **Consequence**: raw filename episode numbers are NOT a stable cross-release identifier. Two torrents of the same show can use different numbering rulers (TMDB-collapsed vs real-world cours). Episode-set comparisons (merge vs replace decisions) must run on the MAPPED episode numbers from the researched episode map, never on raw filename numbers. When the map cannot reconcile the rulers into one answer → existing ambiguity → flag → ask path.
- **Specials inserted mid-sequence**: S0 numbering is not continuous (USJ special inserted at E47–48. AoT Final Chapters = S0E36/37 after S4).
- **Two entries for one show**: Hoshikuzu 2024 live-action (tv/252411), never clash with the anime (tv/217404).
- **Cross-source placement differs**: TMDB puts Washio TV in S2 and the trilogy as standalone movies. TVDB puts the movies in Specials. Churutto has double listing (standalone series + mother-show S0). **Match by title + date, not by season index. Enter each content once.**
- **Junk token word list (empirical)**: `Announcement`/`Game CM`/`Blu-ray CM`/`PV`/`NCOP`/`NCED`/`IV`/`MV`/`Web Preview`/`Transformation Sence`/`On Air Ver.` = classification buckets. Size is not a content signal (a 12.3GB IV is still bonus).
- Lookup order: TMDB season page → Wikipedia episode table → in-library `tvshow.nfo` tmdbid (the only trusted in-library field).

## 1.4 Non-standard content structures (Stop/Manual family)

| Structure | Example | Handling |
|---|---|---|
| **BDMV raw disc image** | Weathering with You 5 discs, 729 files | No single video file. Stop — needs MakeMKV remux to pick the main playlist (`.mpls`), then the normal movie flow |
| **Multi-version same film** | Violet Evergarden movie 1080p + 2160p DoVi + 2160p SDR | User picks the version. DoVi primary means SDR is the fallback |
| **Director collection** | Shinkai 6 files, 5 films | M16 — split. No TMDB collection id to bind |
| **Single-episode torrent** | Welsh & Shedar `- 11` | Partial season: map S1E11, missing 1–10/12 → M20/A10 family |
| **Disc-attached subtitles** | 药屋 `.scjp.ass`/`.tcjp.ass`, Iron Man 3 external `.ass` | Subtitles move beside the matching video during organize. Embedded soft subs count as "has subtitles" |

## 1.5 Specials → S0EXX matching instruction set

Purpose: map non-main-season videos (fractional/named OVA/OAD folder/mini-series) to TMDB S0 episode numbers. One signal is not enough. Walk the signal ladder step by step and cite evidence at each step.

**Two hard preconditions for offset mapping**:

1. Offset episode numbers (mini-series → S0E25+ and similar) need a direct TMDB mother-show S0 listing that proves the episode range before mapping. No listing = invented numbers → do not map. Flag for the user / wait for TMDB evidence.
2. Before mapping, prove the mini-series belongs to the mother show (TMDB mother S0 listing or an official source says so). If it cannot be proven to belong to another show → do not enter this map at all. One episode-map file = one series. Cross-show files are another release's business (task split / independent Notion row). Maomao no Hitorigoto case: same release group does not equal same show.

**Signal ladder (priority order)**:

1. **Explicit filename title** (strongest): `OVA - Moments`, `00 OVA` → match the TMDB S0 title table directly (Moments = Shigatsu S0E01).
2. **Insertion-position token**: `X.5`/`X.9`/`(3.5)`/`(0.5A)`/`(16.5B)` → infer the broadcast window (which two episodes it sits between). Example: TenSura `[24.9]` sits between S1 finale 24 and S2 premiere 25 → inter-scene special.
3. **Broadcast window table match**: take adjacent main-episode air dates from the TMDB season page or Wikipedia. Find the single S0 entry whose air date lands in that window. Japanese Wikipedia broadcast-table special rows (JP title + air date) are the pivot. They connect filename tokens to TMDB S0 entries.
4. **JP title ↔ TMDB EN title comparison**: side story "ヒナタ・サカグチ" = S0E07 'Digression: Hinata Sakaguchi'. Both sides matching counts as verification. One side does not.
5. **Content frame comparison**: CLI `probe` + `frames` extract fixed-position frames plus runtime/embedded-sub facts → agent visually compares against TMDB episode stills or the in-frame title card. Frame ≈ main-episode shot = commentary-type evidence (e.g. Carnival Phantasm SP02). Frame ≈ special still = identity hit. ffprobe/ffmpeg are external binaries. If missing, degrade per the three-state policy (filename tag/uninferable). TMDB has no still → ladder drops to the next rung automatically. No frames (0-byte fixture) → frame-dependent decisions mark "expected ambiguity".
6. **Runtime support**: separates recap episodes (~24 min) from real specials. Also a tool to split same-name different-content cases. **Fallback order: TMDB episode page runtime → JP-Wikipedia runtime → probe (when the local file exists)**. No runtime → runtime-dependent decisions mark "expected ambiguity". Ambiguous counts as a right answer.
7. **Granularity conflict → no auto-match**: source has one file per day. TMDB merges 2–4 days into one episode (AoT Chimichara vs Chibi Theater) → flag for the user to pick. Never auto-merge.

**Confidence rating rules**:

| Evidence | Confidence |
|---|---|
| Ladder 1 or "3 + 4 both sides match" | High |
| Ladder 5 frame match hit (frame ≈ TMDB still or in-frame title card matches) | High (alone or with 3/4) |
| Ladder 5 frame looks like a main-episode shot | Commentary-type support, with runtime tier |
| Only 3 (unique window) or 4 (near title translation) | Medium |
| Only 2 (position inference) or more than one window candidate | Low → do not write the mapping. List as a user question |

**Handoff of an unmapped item**: anything left unmapped becomes a Stage 3 exception row — the user decides there. The organize fail-closed gate is the backstop.

**Forbidden**: position inference alone, auto-merging specials with different granularity, **using an in-library NFO as an answer source** — library NFO is cross-check reference only. The model answer comes from external sources.

## 1.6 Agent flow

1. Decode torrent → file tree.
2. Strip group tags → identify the numbering scheme (§1.1 classification).
3. Online lookup (numbered checklist):
   - 3a. Find the show/movie id: title search. Disambiguate by year and the two-entries trap (§1.3). AniList/TVDB cross-check anime when TMDB is ambiguous.
   - 3b. Read the TMDB season page(s): per-season episode count, air dates, the S0 list.
   - 3c. Read the Wikipedia episode table: broadcast windows, JP titles, runtimes.
   - 3d. Build the numbering map: cumulative → (season, episode) boundaries come from the provider season counts (S1 has n episodes → numbers 1–n are S1, n+1–n+m are S2). Arc folders map by arc-name ↔ TMDB season-name table plus per-folder count check (§1.1).
   - 3e. Check: folder video count vs the mapped season episode count (§1.0 rule 4).
4. Classify each special file (§1.2 taxonomy + junk criteria).
5. Produce episode-map (`tmdb_episode_id` filled from TMDB API/page) + confidence rating.
6. List low-confidence/ambiguous items and ask the user.
7. `task organize` + `task nfo` write to disk — the mapping + NFO tasks replace manual renumbering. Manual scrape stays as optional enrichment (NFO already carries authoritative episode numbers, scrape never renumbers).

## 1.7 16-torrent empirical result table

| Torrent | TMDB | Mapping summary | Confidence |
|---|---|---|---|
| Kamisama Kiss S01 | tv/62741 | S1E1–13 | High |
| Hoshikuzu Telepath | tv/217404 | S1E1–12, SPs junk | High |
| Saijo no Osewa | tv/312849 | S1E1–12, Extra junk | High |
| 药屋 S2 | tv/220542 | Main line = S1E25–48. Minis = S0E25–46 + E49–50 | High/Medium |
| Welsh & Shedar - 11 | tv/335788 | S1E11 (partial season) | High |
| Shigatsu TV+OVA | tv/61663 | S1E1–22 + S0E1 Moments | High |
| AoT full pack | tv/1429 | abs 1–94 → S1–S4. OAD→S0E7,13–19. 88–94→S0E36–37 | High |
| TenSura full pack | tv/82684 | abs 1–72 → S1–S3. Fractional/OAD/Coleus→S0. Guren→movie/876792 | High/Medium |
| Violet Evergarden movie | movie/533514 | Multi-version (DoVi primary), SPs junk | High |
| Shinkai collection | 5×movie (see §1.4) | Director collection. Hoshi no Koe TV/DVD dual version | High |
| Iron Man 3 | movie/68721 | Single film 4K HDR + external ass. Filename has no year, hash-named torrent | High |
| Weathering with You BDMV | movie/568160 | Raw disc 5 discs → remux first | High |
| YuYuYu franchise full pack | tv/71493 + 3 movie + tv/117786 | Arc folder→season sub-range (one season spans two folders). `[00]`→S0E7. Churutto→117786 S1. Trilogy = another cut of S2E1–6. 55 narrative + 84 junk of 139 files | High |
| Kyoukai no Kanata | tv TBD | S1 E1–12. `00 OVA` + Idol Saiban #1–5 → S0 (EXX TBD) | Medium (user note support, not deep-checked) |
| Tasogare Otome | tv TBD | S1 E1–13 (**E13 = hidden special S0E1, user note support**). CM/PV/Info/Creditless = junk. Audio commentary flac = junk sidecar | Medium (user note support, not deep-checked) |
| Carnival Phantasm (full pack) | tv/43295 | S1E1–12. Root `[EX Season 01/02]`→S0E2/E3. `[Fate/Prototype]`→S0E4. `[Special Season]` = three-segment merge (Koha-Ace + HibiChika + Date-hen, granularity conflict flag). `SPs/[SP01]–[SP03]` no descriptor → per-file three-category (SP01/SP03 narrative, SP02 = commentary. Ilya's Castle split two parts in the pack) | Medium (three SP files not item-by-item decided) |

### 1.7.1 Coverage matrix (live census)

| Scheme | Supply side | User library anime | Conclusion |
|---|---|---|---|
| bare NN | 8,652 | 11,846 (41%) | User staple, coverage sufficient |
| EpNN/ENN prefix | 20,146 (58%) | small (legacy packs) | Largest supply-side scheme, §1.1 rule |
| SxxEyy | 2,171 | 981 (4%) | Scene WEB-DL ecosystem = on-air RSS v2 main form |
| SxxEyy absolute (E>200) | Conan S01E1284 evidence | — | Rule: flag per item, no direct map |
| 第N話 CJK | 136 | 752 (548 from one pack) | User practical scheme, §1.1 rule |
| SPxx bare | 136 files / 29 torrents | 1,338 | §1.1.1 family ② evidence |
| SPxx-N multi-part | Bakuon!! SP01-1 | — | §1.1 |
| fractional NN.5 | 573 | 139 | Covered |
| E NN(.5) insert | 80 (tokusatsu) | — | Tokusatsu BD box normal, §1.1 |
| #NNN hash | 270 | — | DVD-era raw group convention, §1.1 |
| junk token | 1,059 | 2,904 + IV 200+ | Word list in §1.2 (includes IV/Teaser/MV/Digest/Drama/Menu_N/EPxx_NCED) |

**Census methodology lesson (2026-12-30)**: the 1935-torrent census classified per-file tokens only. It missed structural relationships between tokens (folder season ↔ cumulative file number). Future census passes must record structure (folder↔number relationships), not only token families.

---

# Part 2 — Decision matrix (torrent content × existing media)

Decision matrix, used to decide how a release proceeds. Path vocabulary follows `formats.md`. Status and stage rules follow `workflow.md`. Deploy semantics follow `workflow.md` §Deploy.

## 2.1 Axes

- **A axis — torrent content** (from `inventory` on staging before organize). Standardized A1–A11: A1 single movie. A2 complete single-season pack. A3 multi-season finished. A4 on-air/unfinished season. A5 specials only. A6 multi-movie. A7 multi-series collection. A8 movie + series mix. A9 extras/subtitles only. A10 partial selected download. A11 single episode. (T1–T7 are user-language aliases.) **A10 = qBit partial file selection** (the user picked a subset of files. Classification uses the selected tree). **A11 = single episode or partial season range** (the torrent covers part of one season: one episode, or E05–12 style). M20 covers both. A root video with no episode token: match title + year against TMDB. A movie listing → A1. A TV episode listing → A11. Size and length never decide.
- **B axis — whether the same show/movie already has media under `library_root`** (agent checks the filesystem before deploy planning).

## 2.2 Decisions

- **Standard**: full flow `bind → stage → organize → nfo → verify → deploy new`.
- **Replace**: same flow, but uses `deploy replace`. Requires explicit user approval.
- **Manual**: flow proceeds, but the fork needs a user decision. No straight CLI path — stop and ask.
- **Blocked**: stop before stage or organize. Report only. Do not change Notion status except the evidence write from `task sync`.
- File-level blockers never write Notion `Blocked`. `Blocked` only comes from qBittorrent evidence via `task sync`. File-level problems go to the user as a report. The row keeps its current judgment status.

## 2.3 Matrix (grouped by case nature)

M numbers stay fixed, never renumber them. A axis (torrent content) and B axis (existing media) are per-row data.

### Group 1 — New acquisition (library has no same-name item, zero conflict)

| M | Torrent content (A) | Existing media (B) | Decision |
|---|---|---|---|
| M01 | A1 single movie | None | Standard |
| M04 | A2 complete single-season pack | Show missing | Standard |
| M09 | A3 multi-season finished | None | Standard (multi-season mapping approved first) |
| M13 | A5 specials only | Show missing | Standard |

### Group 2 — Duplicate (same release exists, zero action)

| M | Torrent content (A) | Existing media (B) | Decision |
|---|---|---|---|
| M03 | A1 single movie | Same release exists | Skip — report duplicate |
| M08 | A2 complete single-season pack | Same season exists | Skip — report duplicate |

### Group 3 — Fill gap (existing show lacks that season/specials folder, pure add)

| M | Torrent content (A) | Existing media (B) | Decision |
|---|---|---|---|
| M05 | A2 complete single-season pack | Show exists, that season folder missing | Pure add — `deploy replace` when the destination season folder is missing: no backup, nothing replaced (promote directly) |
| M14 | A5 specials only | Show exists, `Season 00` missing | Pure add — `deploy replace` when the destination season folder is missing: no backup, nothing replaced (same as M05) |

### Group 4 — Peer replacement / union (candidate covers or extends the target)

| M | Torrent content (A) | Existing media (B) | Decision |
|---|---|---|---|
| M02 | A1 single movie | Same-name movie folder, different release | Replace (explicit approval) |
| M06 | A2 complete single-season pack | Same season exists, full overlap, SAME release group (repack/v2 counts) | Replace (explicit approval) |
| M10 | A3 multi-season finished | Show exists, torrent covers all seasons | Replace `scope series` or per-season loop (explicit approval) |
| M15 | A5 specials only | Show exists, `Season 00` exists | Replace `--scope season --season 0` (explicit approval) |
| M21 | Candidate adds one season folder's worth of content (any A — post-`task split` season items included) | Same show exists, that Season folder (or Season 00) exists, mapped episodes disjoint | Merge — `task deploy merge` (the `task verify` gate applies). Non-disjoint or partial coverage against other seasons of the target → M11. A same-path different-size collision inside the disjoint set hits the merge collision stop before any write. |

### Group 5 — Lossy replacement / ambiguous overlap (candidate coverage short or overlap ambiguous → Manual)

M07/M11 are lossy replacement (candidate coverage short). M22 is ambiguous overlap (user picks merge, replace, or ignore). M21 merge is disjoint addition, not lossy replacement.

| M | Torrent content (A) | Existing media (B) | Decision |
|---|---|---|---|
| M07 | A2 complete single-season pack | Same season exists, candidate lacks target files | Manual — present diff evidence + ask intent. Record decision in Stage 3 approval and action job history entry |
| M11 | A3 multi-season finished | Show exists, target has seasons the torrent lacks | Manual — present evidence + ask intent. Record decision in Stage 3 approval and action job history entry |
| M22 | New torrent matching a row that already holds content (any A) | Overlap ambiguous: competing versions (different group), partial overlap, or contradictory evidence | Manual — Shape 3 exception: merge / replace / ignore, user decides. Ignore = no bind, no re-open, torrent archived |

### Group 6 — Structure block (stop, or row creation with user split)

| M | Torrent content (A) | Decision |
|---|---|---|
| M12 | A4 on-air/unfinished season | Stop — wait for season end |
| M16 | A6 multi-movie | Row creation flow: agent presents per-item facts + recommends opening rows. After approval, run the normal M01 flow per film (split jobs with `task split`) |
| M18 | A8 movie + series mix | Stop — split first |
| M19 | A9 extras/subtitles only, no main video | Stop — not a media release |

### Group 7 — Needs user split/case decision (Manual)

| M | Torrent content (A) | Decision |
|---|---|---|
| M17 | A7 multi-series collection | Row creation flow: present per-show facts + recommend opening rows, create after approval. Split or approve per series (same as M16) |
| M20 | A11 single episode or partial season range (also A10 partial file selection) | Manual — A10 family: ask user intent, record decision in Stage 3 approval and action job history entry |

## 2.4 Agent checks (every time, before deploy planning)

1. `inventory <staging_root>` → classify content into A1–A11.
2. Read `library_root` (or the `--target-root` candidate) → classify B axis.
3. One release maps to one Notion row. The one exception: a multi-season collection torrent splits per season (M10) and binds one job per season row. Any OTHER match of one torrent to several rows is a stop. Multiple single-row matches → stop and ask. Zero matches → present facts + recommend opening a row, create with `notion row-create` after approval.
4. Every deploy requires `verify_status == "passed"` (the CLI enforces it).

## 2.5 Replace approval

- Every deploy needs user approval (the dry-run JSON is the plan artifact).
- Always pass `--scope`: `season` for a TV season folder, `series` for a whole-folder swap. Whole-series scope needs explicit approval.
- `--delete` (old name `--allow-partial-replacement`) needs explicit user acceptance that target-unique files go into backup.
- Backup is never deleted automatically.

## 2.6 Detailed rules

### M01 · M04 · M09 · M13 — New acquisition (`deploy new`)

- Entry: standard flow. Movie uses `organize movie`. Series uses `organize series` with the approved mapping.
- Checks: `destination_root` must not exist. Multi-season/specials mappings go through user approval first.
- Approval: deploy dry-run plan. Commands: `task verify series|movie`, `task deploy new`.
- Failure: destination already exists → error. Stage does not advance. Agent re-checks the B axis.
- Done: deploy exit 0 → `task sync` → `Done`.

### M02 — Same-name movie, different release (`deploy replace`)

- Entry: `target_root` = the existing movie folder. Scope `series` does a whole-folder swap (backup → promote).
- Checks: dry-run `missing_files` must be empty (all target files in the candidate, or inheritable `.nfo`/artwork). Not empty → M07 rules.
- Approval: same as M06 — dry-run plan → one user decision. Empty `missing_files` → one YES is enough.
- Commands: `task verify movie`, `task deploy replace --scope series`. Failure/Done: same as M06.

### M03 · M08 — Duplicate/already deployed

- Checks (all three layers must match before it counts as a duplicate): release tag/group, main video relative path set, and per-file byte size. Run inventory on both sides once.
  - Filename/tag differs → not duplicate → M02/M06.
  - Set differs → different release → M02/M06/M07.
  - Same set + extra extras → superset → M02/M06 approval.
  - Same set + same sizes → duplicate.
  - Same set + different sizes → not a duplicate. Same group with a repack/v2 token → M06. Otherwise competing versions → M22.
- Precedence: run the three-layer duplicate check before M22 classification. The check decides a duplicate or a superset there, not M22.
- Action: no deploy, no Notion change. Report the duplicate. The row stays as is (usually `Done`).
- Ambiguity → stop and ask the user with both inventories side by side. Notion `Done`/TMDB ID is context, not evidence.

### M05 · M14 — Add a new season/specials folder to an existing show

- Semantics: pure add — `deploy replace --scope season --season <n>` when the destination season folder is missing: no backup, nothing replaced. Promote the candidate season folder directly into `target_root/Season {n:02d}` (zero-padded). Folder exists → backup + swap. The same change covers `Season 00` (M14).
- No show-level inheritance: season swap does not touch the target show root.
- Approval: dry-run states "this season is an add, no backup". Commands: `task verify series`, `task deploy replace --scope season --season <n>`.
- Done: deploy exit 0 → `task sync` → `Done`.

### M06 — Same season, same release group repack or v2 (`deploy replace --scope season`)

- Entry: standard flow. Scope: same release group only (repack/v2 counts). Different release group full overlap → M22. Deploy forks.
- Checks: dry-run `missing_files` must be empty (all target episodes/extras in the candidate, or inheritable `.nfo`/artwork). The target `Season NN` folder must exist.
- Approval: one replace approval. State the backup suffix and the loss (`missing_files` empty means no loss).
- Command: `task deploy replace --scope season --season <n>`.
- Notion: standard status. File-level blocks never write `Blocked`.
- Failure: `missing_files` not empty → M07.
- Done: deploy exit 0 → `task sync` → `Done`. Report the backup path.

### M07 — Candidate lacks target files (Manual)

- No generic rule. Agent presents diff evidence (replaced/lost/gained counts + collateral item by item) → asks user intent. The decision goes in the Stage 3 approval and the action job history entry (`deploy_replace`). Facts go to the user and re-derive from qBit/job state on demand.
- CLI `--delete` (old name `--allow-partial-replacement`) still exists as an escape hatch, but is not a flow gate. User intent decides its use.
- Folder swap stays as is. Cross-group release swaps conventionally replace the whole folder.
- Notion: no change before the user decides. Done/failure: same as M06.

### M10 · M11 — Finished multi-season collection

- Entry: standard flow. One staging root, per-file mapping across seasons.
- Checks: mapping clean (every file has an unambiguous season/episode). Specials go into `Season 00`. User approves the multi-season mapping before organize.
- One torrent spanning several real seasons of ONE show: split per season (`task split` with one season-scoped item per season). Bind one job per season row. Rows share the show TMDB ID and differ by `季度`. Each season follows the normal chain and deploys independently (first deploy into a missing season folder is `new`/pure add. A deploy into an already-present season folder takes `merge`.) See §1.1 multi-season collection family rule (folder season + cumulative numbers).
- **M10** torrent covers all target seasons: two CLI paths:
  - `deploy replace --scope series`: one approval, whole-show swap. `missing_files` must be empty (otherwise the user must accept partial loss).
  - Per-season `deploy replace --scope season --season <n>`: N approvals, independent `missing_files` check per season. Show-level metadata stays untouched. The per-season loop is the safer default: small blast radius, zero risk to other seasons.
- **M11** target has seasons the torrent lacks: Manual — present evidence (for example a whole-show swap moves the extra seasons into backup) → ask user intent. Handle only covered seasons one by one, or stop. Record the decision in the Stage 3 approval and the action job history entry (`deploy_replace` or `deploy_merge`).
- No existing show → M09. Done: same as M06.

### M12 · M16–M19 — Stop, split, or row creation

- M12 on-air: wait for season end.
- M16 multi-movie/M17 multi-series: row creation flow — present facts + recommendation + approval. M18 mixed: user splits the release first.
- M19 no main video: not a media release.
- Common: stop before stage/organize. Report only. Do not change Notion status (`Blocked` comes only from qBit evidence via `task sync`).

## 2.7 Done condition (all cases with execution)

Deploy exit 0 → job stage `done` → `task sync` writes `Done` (terminal state, never downgraded). Report release name, destination, episode range, extras count, replace result, and backup path. Manual scrape and Jellyfin scan are optional steps after Done and never roll back `Done`.
