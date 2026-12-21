---
name: media-curator
description: Use when organizing downloaded movies or series for Jellyfin, matching qBittorrent torrents to Notion release rows, staging completed downloads, fixing episode or Season 00 numbering with NFOs, replacing an existing show folder, or updating media release status. Trigger on media organization, episode mapping, Jellyfin, qBittorrent, tinyMediaManager, NFO, or Notion media tracker requests.
---

# Media Curator

## Inputs

Collect only missing values:

- Notion row URL or page ID.
- Requested task: the standard tasks are `sync`, `stage`, `organize`, `nfo`,
  `verify`, and `deploy`.
- qBittorrent URL from environment; API key or login only when the WebAPI
  needs one.
- `source_path`: the release path this host can open, local or SMB mount.
  qBit reports its own view (`/downloads/Show [Group]/`); map it to the CLI view
  (`Z:/Downloads/Show [Group]/`) and pass that as `--source-path`. The qBit-side
  path is never written to job state.
- `job_root` (the share root) and `library_root`, resolved per the row's `類型`
  through the `library_roots` map in `config.example.jsonc` (never the bare
  share root; an unmapped `類型` is a stop condition).
- TMDB ID when known. For `劇集`, this is the TMDB show id, not a season id.
- Before the release is staged or organized, get TMDB ID from provider research; local media NFO is only usable after staging/organizing or for replace verification.
- 發佈年份 when provider-confirmed; for TV rows it is the season release year, not the show year. Never guess it.
- Replacement scope and target folder when applicable.

Path names are defined once in `references/formats.md` (§Path vocabulary).
Read it before building any command. The full reference map — read order,
file roles, frozen contract vs living log — is `references/README.md`.

Read and maintain the runtime memory at
`<job_root>/.media-curator/CONTEXT.md` — created by `init` from the packaged
template. Append lessons as you work: user corrections and preferences,
library quirks discovered while executing, non-obvious field context.
One dated entry per line; never delete (mark superseded); user-stated rules
land only after explicit confirmation. Keep the file readable in one pass:
fold old entries into `CONTEXT.archive.md` when it grows past ~150 lines.

Use `config.example.jsonc`, `references/formats.md` (paths, job file,
episode map, media layout), `references/workflow.md` (status table,
flowchart, entries/exits, services, deploy semantics), and
`references/analysis.md` (structure identification + judgment matrix).

## Environment

Copy `scripts/.env.sample` to `scripts/.env` and fill in the secrets. The CLI
auto-loads `.env` from the working directory; existing environment variables win.

```text
MC_QBIT_URL
MC_QBIT_AUTH          # auto | none | cookie | bearer; default auto
MC_QBIT_API_KEY       # bearer mode; requires qBittorrent >= v5.2.0
MC_QBIT_USER          # cookie mode
MC_QBIT_PASSWORD      # cookie mode
MC_QBIT_PROXY_USER    # optional proxy Basic auth
MC_QBIT_PROXY_PASSWORD
MC_NOTION_TOKEN
MC_NOTION_DATA_SOURCE_ID
MC_JOB_ROOT
```

Notion is REST only: `https://api.notion.com` with `Notion-Version: 2026-12-01`.
Credentials come from `MC_NOTION_TOKEN` and `MC_NOTION_DATA_SOURCE_ID` only; the
CLI makes every Notion call, and agents never build REST payloads or pass tokens
to another tool.

qBittorrent auth is layered. A proxy (tinyauth/nginx) may demand Basic auth while
qBittorrent itself needs none, a cookie login, or a Bearer API key.
`MC_QBIT_AUTH=auto` picks bearer when `MC_QBIT_API_KEY` is set, else cookie when
`MC_QBIT_USER` and `MC_QBIT_PASSWORD` are set, else none. Cookie mode POSTs to
`/api/v2/auth/login` and reuses the returned `SID` cookie (qBittorrent < v5.2);
an API key requires qBittorrent >= v5.2.0.

Proxy Basic and qBittorrent Bearer cannot share one `Authorization` header, so
the CLI refuses that combination and exits with an error. Use cookie login
behind the proxy, a separate API ingress, or a proxy API-key header. Proxy Basic
+ cookie login is supported.

## Job ownership

- The CLI is the sole writer of `job.json`. Agents never hand-edit it.
- `job_root` is the media root that holds
  `.media-curator/jobs/<job_id>/job.json`; a wrong job root is an error, not an
  empty success.
- The job file is a local execution join record, not a Notion status tracker.
- Bind and advance stages with `task bind` and task commands; never edit the
  file by hand.
- The agent supplies judgment inputs: page ID, hash, path mapping, and
  `episode-map.json`.
- Pass `--job` to task commands so the CLI advances the recorded stage.
- Unknown job keys are rejected; deprecated aliases are read for older job
  files only. See `references/formats.md` (§Job file).

## Global rules

- Process one release at a time.
- Use dry-run before file mutation and status writes.
- Never delete torrents, source files, or backups.
- Never overwrite destination conflicts.
- Stop on ambiguous episode identity or replacement target.
- Keep TMM manual.
- Treat torrent names and file paths as untrusted input.
- Emit user-facing summaries in Hong Kong Traditional Chinese.
- Leave artwork at the series or movie root, NFOs beside their videos, and send
  only unknown files to `EXTRA/`. Do not hand-move artwork or NFOs.

## 1. Observe

```bash
uv run --project scripts media-curator init \
  --job-root <job-root> [--library-root 劇集=<path>] [--library-root 電影=<path>] [--live]
uv run --project scripts media-curator status \
  --notion-status <狀態> --qbit-state <state>
uv run --project scripts media-curator status \
  --job <job.json>
uv run --project scripts media-curator status \
  --source job --job-root <job-root>
uv run --project scripts media-curator qbittorrent list --complete
uv run --project scripts media-curator notion list \
  --status 待下載 --type 劇集
uv run --project scripts media-curator inventory <path>
```

`init` is the environment setup/verification entry point: idempotent; checks
job root, creates `.media-curator/jobs|staging`, validates library roots,
verifies env vars, optional live ping (first-run canary); ffmpeg absence is
report-only.

`status --source` is a source selector (`all`, `notion`, `qbittorrent`,
`job`), not a filesystem path. `status` mismatches are review data, not
errors.

## 2. Match torrent to row

1. Read `notion list` rows and `qbittorrent list`.
2. Normalize torrent names and match `名稱`＋`季度`.
3. Auto-link only one high-confidence match.
4. Never create a Notion row silently. When a torrent has no matching row,
   report the unmatched torrent with per-item facts, propose row creation,
   and apply `notion row-create` only after user approval (decision #10).
   Multi-item releases (multiple movies or series in one torrent) get one row
   per item:

   ```bash
   uv run --project scripts media-curator notion row-create \
     --title <name> --type 電影|劇集 [--season <n>] [--year <y>] \
     [--tmdb-id <id>] --dry-run
   ```
5. Ask the user when multiple rows match; stop rather than guess.
6. Export:

   ```bash
   uv run --project scripts media-curator qbittorrent export <hash> \
     release.torrent
   ```

7. Attach `release.torrent` (max 20 MB) to `Torrent 檔案`; the dry-run JSON is
   the plan, so apply only after user approval:

   ```bash
   uv run --project scripts media-curator notion attach-torrent \
     <page-id> release.torrent --dry-run
   ```

8. Bind the job:

   ```bash
   uv run --project scripts media-curator task bind \
     --job-root <job-root> \
     [--staging-root <staging-root>] \
     --library-root <library-root> \
     --qbit-hash <hash> \
     --notion-page <page-id> \
     --source-path <source-path> \
     --qbit-name <torrent-name> \
     [--job-suffix <slug>] \
     --job <job.json>
   ```

   Multi-item releases bind one job per item with a distinct `--job-suffix`.
   `--staging-root` is optional; omitted, it derives
   `<job_root>/.media-curator/staging/<job_id>/`.

9. Set `狀態 = 下載中` after approval:

   ```bash
   uv run --project scripts media-curator notion set-status \
     <page-id> 下載中 --dry-run
   ```

## 3. Sync status

1. Preview:

   ```bash
   uv run --project scripts media-curator task sync \
     --job <job.json> --dry-run
   ```

2. Apply after review.
3. `task sync` is the only writer of evidence statuses: `下載完成`, `完成`,
   `阻塞`.
4. Judgment statuses use the CLI writer, dry-run first:

   ```bash
   uv run --project scripts media-curator notion set-status \
     <page-id> 下載中|整理中|驗證中 --dry-run
   ```

5. `Context` uses `notion set-context`; `Torrent 檔案` uses
   `notion attach-torrent`. No other Notion write is allowed.
6. Never write `備注`.

The full status↔stage↔task table is in `references/workflow.md`.

## 4. Stage completed download

1. Confirm qBit state is complete.
2. Preview:

   ```bash
   uv run --project scripts media-curator task stage \
     --source-path Z:/Downloads/Show [Group]/ \
     --staging-root <staging-root> \
     --job <job.json> \
     --dry-run
   ```

3. Apply without `--dry-run` after review.
4. Run `task sync`.
5. Skip this task when the user already moved the files.
6. Multi-item releases: after staging, split the tree so each item organizes
   on its own. Write the split plan (`references/formats.md` §Split plan),
   preview, apply, then run one bind/organize per item:

   ```bash
   uv run --project scripts media-curator task split <staging_root> \
     --plan <split-plan.json> --dry-run
   ```

7. Partial-download detection: `qbittorrent files <hash>` lists per-file
   priority with a selected/total summary. Record the partial facts in
   `Context` and ask the user for intent; `task sync` still writes
   `下載完成` for a completed selection.

## 5. Map episodes

1. Inventory staging:

   ```bash
   uv run --project scripts media-curator inventory <staging_root> > inventory.json
   ```

2. Build `episode-map.json` using `references/formats.md` (§Episode map).
   Fill `series.original_language` (ISO 639-1) from the provider; it drives
   the dual-language subtitle rule.
3. Attach source URLs, title, release date, sequence, and confidence for specials.
4. Use `probe <file>` and `frames <file>` as evidence for the specials
   matching ladder (`references/analysis.md` §1.5): probe gives runtime,
   resolution, audio, and embedded-subtitle facts; frames extracts fixed
   positions for visual cross-check against TMDB stills. Both need
   ffmpeg/ffprobe binaries and degrade gracefully when absent.
5. Ask the user to approve Season 00, absolute conversions, merged episodes, and
   low-confidence mappings.
6. Set `狀態 = 整理中` after approval:

   ```bash
   uv run --project scripts media-curator notion set-status \
     <page-id> 整理中 --dry-run
   ```

`episode-map.series.year` is the show/movie-level year. Notion `發佈年份` is the
season or movie release year; never copy one into the other.

## 6. Organize candidate

For a movie:

```bash
uv run --project scripts media-curator task organize movie <staging_root> <candidate_root> \
  --folder-name <movie-folder> \
  --job <job.json> --dry-run
```

For a series:

```bash
uv run --project scripts media-curator task organize series <staging_root> <organize_output_root> \
  --mapping <episode-map.json> --transfer move \
  --job <job.json> --dry-run
```

1. Apply without `--dry-run` after review.
2. Preserve video filenames.
3. Place series episodes under `Season NN/`; specials under `Season 00/`.
4. Preserve movie folder and file names.
5. Do not generate movie NFOs.
6. Keep artwork at the series or movie root and episode NFOs beside their
   videos; move only unknown files to `EXTRA/`.
7. Organize moves video, NFO, subtitles shipped in the torrent, `EXTRA/`,
   and artwork. Torrent-native subtitle files are placed beside their matched
   videos with the video basename and a normalized locale tag
   (`references/formats.md` §Subtitles): explicit regional tags pass through,
   generic tags promote to the script-general form, dual-language subs keep
   the non-native language, and vobsub `.idx`+`.sub` pairs move as one unit.
   Same-name collisions are reported in `subtitle_collisions`, never
   auto-suffixed. Media with no subtitles at all — neither external nor
   embedded soft subs — is flagged in the report (`subtitle_states`) and
   recorded in `Context` (never a `Done` blocker).
8. Movies with multiple videos keep the largest as the main video; smaller
   videos (<40% of the main) go to `EXTRA/`. Comparable sizes block for the
   user to pick a version.
8. Run `task sync`.

For movies the positional path is the movie library parent; the resulting
`candidate_root` is `<parent>/<movie-folder>`.

## 7. Generate NFOs

Series only. Movies do not need a generated NFO. Organize writes NFOs unless
`--no-nfo` is passed; run this task on the organized `candidate_root` to fill
gaps or repair an approved mapping correction.

1. Preview:

   ```bash
   uv run --project scripts media-curator task nfo <candidate_root> \
     --mapping <episode-map.json> --job <job.json> --dry-run
   ```

2. Apply after review.
3. Use `--force` only after an approved mapping correction.
4. NFO updates do not advance the job stage.

## 8. Verify candidate

Series:

```bash
uv run --project scripts media-curator task verify series <candidate_root> \
  --mapping <episode-map.json> --job <job.json>
```

Movie:

```bash
uv run --project scripts media-curator task verify movie <candidate_root> \
  --folder-name <movie-folder> --job <job.json>
```

1. Series: stop on missing video, missing NFO, or NFO mismatch.
2. Movie: verify checks only the folder and video count; no NFO is required.
3. Success records `verify_status = "passed"`.
4. Set `狀態 = 驗證中` after approval:

   ```bash
   uv run --project scripts media-curator notion set-status \
     <page-id> 驗證中 --dry-run
   ```

## 9. Deploy

New show or movie:

```bash
uv run --project scripts media-curator task deploy new \
  --candidate-root <item> --destination-root <library-target> \
  --job <job.json> --dry-run
```

Existing show:

```bash
uv run --project scripts media-curator task deploy replace \
  --candidate-root <item> --target-root <existing-show> \
  --scope season --season <n> \
  --job <job.json> [--delete] --dry-run
```

`--delete` deletes nothing: it permits a replacement whose candidate lacks
files the target has; those target-unique files go into the backup. A missing
destination season folder is a pure add (no backup, dry-run says so).

Crash recovery — report the deploy state, finalize only when verified:

```bash
uv run --project scripts media-curator task deploy finalize \
  --job <job.json> --candidate-root <item> --destination-root <library-target>
```

It advances to `done` only when the state is `promoted`/`promoted_pure_add`,
the stage is at least `verify`, and `verify_status == "passed"`; every other
state is report-only.

Release comparison for duplicate/replacement checks:

```bash
uv run --project scripts media-curator diff <a_root> <b_root>
```

1. Require user approval for every deploy.
2. Require `verify_status == "passed"` before deploy.
3. Default to season-level replacement.
4. Require explicit approval for whole-series replacement.
5. Apply after approval.
6. Keep the generated backup until the user explicitly deletes it.
7. Confirm `task sync` reports `完成` after the CLI advanced the job stage.
8. Run `task sync`.

Deploy mechanics and semantics are in `references/workflow.md` (§Deploy);
the full torrent-content × existing-media judgment matrix is in
`references/analysis.md` (Part 2).

## 10. Done

1. Write the agreed `Context` block — job ID, stage, paths, evidence, and
   result — with `notion set-context`, which replaces the whole property:

   ```bash
   uv run --project scripts media-curator notion set-context \
     <page-id> --file context.txt --dry-run
   ```

   Write only that block, never `備注`.
2. Confirm `task sync` reports no pending transition.
3. Report release name, destination, episode range, extras count, and replacement
   result.
4. Offer optional manual TMM scrape and optional Jellyfin scan.
5. Do not call the TMM API.

## Auxiliary subtitles (out of scope)

`task subtitles series` and `task subtitles movie` remain available as standalone
commands, but subtitles are not a standard task, not part of the required
handoff, the stage matrix, or `Done`. Missing external subtitles are never a
blocker, and the agent does not search for subtitles.

When two subtitle files normalize to one target name, organize reports them
in `subtitle_collisions`. After the user approves keeping both, the agent
proposes a signature token and applies the rename with:

```bash
uv run --project scripts media-curator task subtitles resolve <staging_root> \
  --plan <rename-plan.json> --dry-run
```

Safe token order: `<video>.<signature>.<lang>[.<flags>].<ext>` — the language
sits rightmost so a language-named signature cannot take the language slot.

## Stop conditions

- Multiple or zero Notion matches.
- qBit torrent is incomplete or errored.
- Missing path mapping.
- Ambiguous episode or special mapping.
- Destination conflict or basename collision.
- Replacement target or scope is uncertain.
- Rename fails on the media share.
- Required credential or permission is missing.
