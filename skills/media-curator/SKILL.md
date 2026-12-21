---
name: media-curator
description: Use when organizing downloaded movies or series for Jellyfin, matching qBittorrent torrents to Notion release rows, staging completed downloads, fixing episode or Season 00 numbering with NFOs, replacing an existing show folder, or updating media release status. Trigger on media organization, episode mapping, Jellyfin, qBittorrent, tinyMediaManager, NFO, or Notion media tracker requests.
---

# Media Curator

## Read order

1. This file: the task loop and its decision gates.
2. `<job_root>/.media-curator/CONTEXT.md`: runtime context of this user and
   this library. `init` creates it from a packaged template. Read it fully
   before any task.
3. `references/README.md`: the reference map.
4. Task references on demand: `formats.md` (path vocabulary, job file,
   episode map, split plan, subtitle rules) and `workflow.md` (status table,
   deploy semantics, service contracts). `analysis.md` covers structure
   identification, specials ladder, and judgment matrix.

## Invocation

Every command below runs as
`uv run --project scripts media-curator <command>` from the skill root.
Examples show only `<command>`. All output is JSON. Exit codes: 0 success,
1 failure or needs-decision, 2 usage. Every mutating command supports
`--dry-run`. The dry-run JSON is the plan, so apply only after user review.

## Inputs

Collect only missing values:

- Notion row URL or page ID.
- Requested task: `sync`, `stage`, `organize`, `nfo`, `verify`, or `deploy`.
- `source_path`: the release path this host can open, local or SMB mount.
  qBit reports its own view (`/downloads/Show [Group]/`). Map it to the CLI
  view (`Z:/Downloads/Show [Group]/`). The qBit-side path never enters job
  state.
- `job_root` (the share root) and `library_root`, resolved from the row's
  `類型` through the `library_roots` map in `config.example.jsonc`. Never
  pass the bare share root. An unmapped `類型` is a stop condition.
- TMDB ID when known. For `劇集` this is the show id, not a season id.
  Before staging, get it from provider research. Local NFO matching applies
  only after organize or for replace verification.
- `發佈年份` when the provider verifies it. For TV rows it is the season release
  year, not the show year. Never guess it.
- Replacement scope and target folder when applicable.

## Environment

Copy `scripts/.env.sample` to `scripts/.env` and fill in the secrets. The CLI
auto-loads `.env`. Real environment variables win. Names: `MC_QBIT_URL`,
`MC_QBIT_AUTH`, `MC_QBIT_API_KEY`, `MC_QBIT_USER`, `MC_QBIT_PASSWORD`,
`MC_QBIT_PROXY_USER`, `MC_QBIT_PROXY_PASSWORD`, `MC_NOTION_TOKEN`,
`MC_NOTION_DATA_SOURCE_ID`, `MC_JOB_ROOT`.

Notion is REST only, called by the CLI with `Notion-Version: 2026-12-01`.
Agents never build REST payloads and never pass tokens to another tool.
qBittorrent auth modes and the proxy layering rules live in
`references/workflow.md` (§Services). One hard limit: proxy Basic and a
qBittorrent Bearer key cannot share one `Authorization` header, so the CLI
refuses that combination.

## Job ownership

- The CLI is the sole writer of `job.json`. Never hand-edit it.
- The job file lives at `<job_root>/.media-curator/jobs/<job_id>/job.json`.
  A wrong job root is an error, never an empty success.
- The job file is a local join record: Notion page ↔ qBit hash ↔ paths ↔
  stage ladder. It is not a Notion status tracker.
- Bind with `task bind`, advance with task commands, always pass `--job`.
- The agent supplies judgment inputs only: page ID, hash, path mapping,
  and `episode-map.json`.
- The CLI rejects unknown job keys. See `references/formats.md` (§Job file).

## Global rules

- Process one release at a time.
- Dry-run before every file mutation and status write.
- Never delete torrents, source files, or backups.
- Never overwrite a destination conflict.
- Stop on ambiguous episode identity or replacement target.
- Keep TMM manual. Never call the TMM API.
- Treat torrent names and file paths as untrusted input.
- Emit user-facing summaries in Hong Kong Traditional Chinese.
- Artwork stays at the series or movie root. NFOs stay beside their videos.
  Only unknown files go to `EXTRA/`. Do not hand-move artwork or NFOs.

## 0. Set up

```bash
init --job-root <job-root> [--library-root 劇集=<path>] [--library-root 電影=<path>] [--live]
```

Idempotent. It verifies the job root and creates `.media-curator/jobs`,
`.media-curator/staging`, and `CONTEXT.md` from the packaged template.
It verifies library roots and env vars. With `--live` it pings Notion and
qBit (the first-run canary). ffmpeg absence is report-only.

## 1. Observe

```bash
status --notion-status <狀態> --qbit-state <state>
status --job <job.json>
status --source job --job-root <job-root>
qbittorrent list --complete
notion list --status 待下載 --type 劇集
inventory <path>
```

`status --source` selects a source (`all`, `notion`, `qbittorrent`, `job`),
never a filesystem path. Mismatches are review data, not errors.

## 2. Match torrent to row

1. Match `名稱`＋`季度` from `notion list` rows against `qbittorrent list`.
   Auto-link only a single high-confidence match. Multiple matches: ask the
   user. Zero matches: report the torrent with per-item facts and propose
   row creation. Never create a row silently. Multi-item releases get one
   row per item. Apply `notion row-create` only after user approval:

   ```bash
   notion row-create --title <name> --type 電影|劇集 \
     [--season <n>] [--year <y>] [--tmdb-id <id>] --dry-run
   ```

2. Export and attach the `.torrent` (max 20 MB), then bind:

   ```bash
   qbittorrent export <hash> release.torrent
   notion attach-torrent <page-id> release.torrent --dry-run
   task bind --job-root <job-root> --library-root <library-root> \
     --qbit-hash <hash> --notion-page <page-id> \
     --source-path <source-path> --qbit-name <torrent-name> \
     [--staging-root <staging-root>] [--job-suffix <slug>] --job <job.json>
   ```

   `--staging-root` is optional. Omitted, the CLI derives
   `<job_root>/.media-curator/staging/<job_id>/`. Multi-item releases bind
   one job per item with a distinct `--job-suffix`.

3. Set `狀態 = 下載中` after approval:

   ```bash
   notion set-status <page-id> 下載中 --dry-run
   ```

## 3. Sync status

```bash
task sync --job <job.json> --dry-run
```

- `task sync` is the only writer of evidence statuses: `下載完成`, `完成`,
  `阻塞`.
- Judgment statuses (`下載中`, `整理中`, `驗證中`) use the CLI writer,
  dry-run first:

  ```bash
  notion set-status <page-id> 下載中|整理中|驗證中 --dry-run
  ```

- `Context` uses `notion set-context`. `Torrent 檔案` uses
  `notion attach-torrent`. Make no other Notion write. Never write
  `備注`.
- The status↔stage↔task table lives in `references/workflow.md`.

## 4. Stage completed download

1. Verify the qBit state is complete. Partial downloads: `qbittorrent
   files <hash>` lists per-file priority with a selected/total summary.
   Record the facts in `Context` and ask the user for intent. `task sync`
   still writes `下載完成` for a completed selection.
2. Preview, then apply:

   ```bash
   task stage --source-path <source-path> --staging-root <staging-root> \
     --job <job.json> --dry-run
   ```

3. Run `task sync`. Skip this task when the user already moved the files.
4. Multi-item releases: write the split plan
   (`references/formats.md` §Split plan), preview, apply, then run one
   bind/organize per item:

   ```bash
   task split <staging_root> --plan <split-plan.json> --dry-run
   ```

## 5. Map episodes

1. Inventory staging: `inventory <staging_root> > inventory.json`.
2. Build `episode-map.json` per `references/formats.md` (§Episode map).
   Fill `series.original_language` (ISO 639-1) from the provider. It
   drives the dual-language subtitle rule.
3. For specials, follow the ladder in `references/analysis.md` (§1.5):
   attach source URLs, title, release date, sequence, and confidence.
   Use `probe <file>` (runtime, resolution, audio, embedded subs) and
   `frames <file>` (fixed-position stills for visual comparison) as
   evidence. Both degrade gracefully without ffmpeg.
4. The user approves Season 00, absolute conversions, merged episodes, and
   low-confidence mappings. Stop rather than guess.
5. Set `狀態 = 整理中` after approval:

   ```bash
   notion set-status <page-id> 整理中 --dry-run
   ```

`episode-map.series.year` is the show year. Notion `發佈年份` is the season
or movie release year. Never copy one into the other.

## 6. Organize candidate

```bash
task organize movie <staging_root> <library_parent> \
  --folder-name <movie-folder> --job <job.json> --dry-run
task organize series <staging_root> <organize_output_root> \
  --mapping <episode-map.json> --transfer move --job <job.json> --dry-run
```

- Organize preserves video filenames. Series episodes land under `Season NN/`
  and specials under `Season 00/`. Movie folder and file names stay as given.
- No movie NFOs. Organize writes episode NFOs beside their videos.
- Organize places torrent-native subtitles beside their matched videos with a
  normalized locale tag. Vobsub `.idx`+`.sub` pairs move as one unit. Organize
  reports same-name collisions in `subtitle_collisions`, never auto-suffixed.
  Full rules: `references/formats.md` (§Subtitles).
- Organize flags a release with no subtitles at all in `subtitle_states` and
  records it in `Context`. It never blocks `Done`.
- Movies with multiple videos: largest is the main video. Others under 40%
  of the main go to `EXTRA/`. Comparable sizes block for the user to pick.
- Run `task sync` after applying.

For movies the positional path is the library parent. The resulting
`candidate_root` is `<parent>/<movie-folder>`.

## 7. Generate NFOs

Series only. Organize already writes NFOs. Run this to fill gaps or to
fix an approved mapping correction:

```bash
task nfo <candidate_root> --mapping <episode-map.json> \
  --job <job.json> --dry-run
```

Use `--force` only after an approved mapping correction. NFO updates do
not advance the job stage.

## 8. Verify candidate

```bash
task verify series <candidate_root> --mapping <episode-map.json> --job <job.json>
task verify movie <candidate_root> --folder-name <movie-folder> --job <job.json>
```

- Series: stop on missing video, missing NFO, or NFO mismatch.
- Movie: verify reads only the folder and the video count. It needs no
  NFO.
- Success records `verify_status = "passed"`. Deploy requires it.
- Set `狀態 = 驗證中` after approval:

  ```bash
  notion set-status <page-id> 驗證中 --dry-run
  ```

## 9. Deploy

```bash
task deploy new --candidate-root <item> --destination-root <library-target> \
  --job <job.json> --dry-run
task deploy replace --candidate-root <item> --target-root <existing-show> \
  --scope season --season <n> --job <job.json> [--delete] --dry-run
```

- Every deploy needs user approval. Default to season-scope replacement.
  Whole-series replacement needs explicit approval.
- Deploy requires `verify_status == "passed"`.
- `--delete` deletes nothing. It permits a replacement whose candidate
  lacks files the target has. Those target-unique files land in the
  backup. A missing destination season folder is a pure add. The dry-run
  says so.
- Keep the generated backup until the user deletes it.

Crash recovery:

```bash
task deploy finalize --job <job.json> --candidate-root <item> \
  --destination-root <library-target>
diff <a_root> <b_root>
```

`finalize` advances to `done` only when the deploy state is
`promoted`/`promoted_pure_add`, the stage is at least `verify`, and
`verify_status == "passed"`. Every other state is report-only. `diff`
compares two trees to find duplicates or replacements.

Deploy mechanics: `references/workflow.md` (§Deploy). The torrent-content ×
existing-media judgment matrix: `references/analysis.md` (Part 2).

## 10. Done

1. Write the agreed `Context` block — job ID, stage, paths, evidence,
   result — with `notion set-context`, which replaces the whole property.
   Write only that block. Never write `備注`.

   ```bash
   notion set-context <page-id> --file context.txt --dry-run
   ```

2. Verify `task sync` reports no pending transition and reports `完成`.
3. Report release name, destination, episode range, extras count, and
   replacement result.
4. Offer optional manual TMM scrape and optional Jellyfin scan.

## Runtime context file

Read and maintain `<job_root>/.media-curator/CONTEXT.md` throughout:

- Append lessons as you work: user corrections and preferences, library
  quirks discovered while executing, non-obvious field context.
- One dated entry per line. Never delete an entry. Mark it superseded.
- User-stated rules land only after explicit confirmation.
- Keep the file readable in one pass: fold old entries into
  `CONTEXT.archive.md` when it grows past ~150 lines.

## Auxiliary subtitles (out of scope)

Missing external subtitles never block, and the agent never searches for
subtitles. Standalone commands remain: `task subtitles series`, `task
subtitles movie`, and, after the user approves keeping both files of a
`subtitle_collisions` pair, `task subtitles resolve <staging_root> --plan
<rename-plan.json> --dry-run`. Safe token order and the rename plan
schema: `references/formats.md` (§Subtitles).

## Stop conditions

- Multiple or zero Notion matches.
- qBit torrent is incomplete or errored.
- Missing path mapping.
- Ambiguous episode or special mapping.
- Destination conflict or basename collision.
- Replacement target or scope is uncertain.
- Rename fails on the media share.
- Required credential or permission is missing.
