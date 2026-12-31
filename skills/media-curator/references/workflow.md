# Workflow contract

Owner for pipeline behavior (status↔stage↔task, entry/exit, services, deploy,
next steps). Data shapes: `formats.md`. Judgement: `analysis.md`.

## Status↔stage↔task

| Notion status | Job stage | Writer | Trigger |
|---|---|---|---|
| `Pending` | — | User | Row exists, no torrent chosen, no job yet. Replaces `tbc` |
| `Todo` | — | User | `notion row-create` default. User adds the torrent |
| `Downloading` | `download` | `notion set-status` (automatic) | `task bind` succeeded, torrent running |
| `Downloaded` | `download` | `task sync` (evidence) | qBittorrent reports complete |
| `Organizing` | `stage`→`organize` | `notion set-status` (automatic) | `task organize` run applied |
| `Done` | `done` | `task sync` (evidence) | Deploy succeeded and verification passed. Terminal except a new-hash re-open |
| `Blocked` | any | `task sync` (evidence) | qBittorrent `error` or `missingFiles`. Torrent missing from qBit on an incomplete job (reason: torrent no longer in qBit). Cleared by fresh qBittorrent evidence |

Status values use capital letters. No mapping layer exists.

## State rules

- The status lifecycle is automatic: `Downloading` at bind, `Downloaded` on qBit
  completion, `Organizing` after organize applies, `Done` after deploy. The row
  stays `Downloaded` or `Organizing` while verification runs. Verify writes no
  status. Never ask the user for a status write.
- The stage ladder is monotonic: `download < stage < organize < verify < done`.
  The CLI refuses regressions.
- Standard tasks: `sync`, `stage`, `organize`, `nfo`, `verify`, `deploy`.
  `task subtitles series|movie` are auxiliary, do not advance the stage, and are
  never required for `Done`.
- `task organize` writes episode NFOs. Every video under staging needs an
  episode-map entry before organize applies. A video with no entry stops organize
  (fail-closed) and lists the file. The agent flags it for the user. A re-run
  skips a same-size destination (`already_placed`), re-pairs its subtitles, and
  fixes a missing NFO. `task nfo` fills gaps or applies an approved correction
  (`--force` only then), updates job artifacts, and does not advance the stage.
  Any NFO rewrite by `task nfo` clears the job's `verify_status` — re-verify
  before deploy. `task deploy` requires `verify_status == "passed"`.
- `task sync` is the only writer of evidence transitions: `Downloaded`, `Done`,
  `Blocked`. `Blocked` comes ONLY from qBittorrent evidence (`error`,
  `missingFiles`, or a missing torrent on an incomplete job — no longer in qBit).
  A `Done` job keeps terminal protection. A filesystem failure — destination
  conflict, verify failure,
  rename failure — NEVER writes Notion `Blocked`. Filesystem failures,
  partial-download facts, and blocked evidence are report-only. Report them to
  the user and derive facts from qBit or job state on demand. Write no Notion
  property beyond statuses and `Torrent Name`.
- `task sync` writes `Done` only when the stage is `done` and verification
  passed. `Blocked` clears on fresh qBittorrent evidence. `task sync` applies
  the applicable evidence transition.
- `Done` is terminal except for a re-release. A NEW hash bound to a `Done` row
  re-opens the row. `task sync` appends to the NEW job's history:
  `[YYYY-MM-DD] re-open: Done row received new hash <hash12> (<name>)`. No
  The flow writes no `Context` property. A `Done` row without a new job never
  downgrades.
- A torrent already complete at match time goes `Todo` → `Downloading` at bind,
  then `Downloaded` on the next sync.
- Multi-torrent row: one row may carry several torrents (split season). Bind one
  job per torrent with a distinct `--job-suffix`. `task sync` aggregates evidence
  per page: any error → `Blocked`, else any in-progress → `Downloading`, all
  complete → `Downloaded`. `task sync` appends one line per bound torrent to
  `Torrent Name` from the job's torrent name. Existing lines are never
  rewritten. `task sync` records every release group on a split-season row.
  One torrent matching several rows is a stop condition.
- `Torrent Name` is append-only. The agent never writes it. The `.torrent`
  archive copy at
  `<runtime_root>/.media-curator/torrents/<hash12>.torrent` is the only torrent
  history location. The database has no `Context` or `Torrent 檔案` property.
- No path writes `Notes` or creates a Notion row silently. `notion row-create`
  defaults `Status` to `Todo`. Row creation requires the approved flow: dry-run
  plan, user approval, then create. A torrent with no matching row matches
  normalized title + season against candidate rows. Zero matches: ask the user
  for Destination, release year, and TMDB id before proposing the row. Multiple
  matches: ask and stop until decided.
- Duplicate torrent suspicion: candidate normalized title + season matches a row
  with an existing bound job. Such a candidate never auto-binds. Run Stage 3
  classification with `qbittorrent files` evidence. Default: ignore and archive
  the torrent. The user may pick replace.
- Duplicate torrent suspicion, unbound row: several candidate torrents matching
  one row that has no bound job yet. Never auto-bind any of them. Stage 3 lists
  every candidate (hash, name, size, age) and the user picks one to bind. The
  others archive. Default when the user does not answer: ask again. Never
  auto-pick.
- Mid-batch pause: user "stop" means the agent finishes at the next mutation-free
  point. Job state already lives on disk. Report Shape 1 with a resume pointer.
- Discovery never lies. Zero job files is the normal state of a fresh install.
  The error signal: a row that carries a bound torrent (a `Torrent Name` line)
  but has no matching job file. Report it and stop for the user. A wrong runtime
  root is an error.
- Destination paths: destination path = `<runtime_root>/<Destination value>`.
  The folder `<runtime_root>/<Destination>` does not exist → stop and report.
  An unmapped-looking Destination takes the same folder test.
- `notion list` fetches all pages by default. `limited: true` appears only when
  an explicit `--limit` stops pagination. `limited: true` is a hard stop for
  every consumer.
- Host race guard: a mutating task command fails when another host touched the
  job within 30 minutes (`last_host`, `last_op_ts`). Report and stop.
- Multi-item releases: create the approved rows and archive the `.torrent` per
  row first. Run `task split`. Then bind one job per item with `--staging-root
  <staging>/_items/<name> --job-suffix <slug>`. Each item flows independently.
- Multi-season single torrent: `task split` items may be season-scoped — one item
  per season folder, one bind per season row. `Season` rows of one show share the
  show's `TMDB ID`. Walk: `inventory` → seasons detected → split plan (season
  items) → bind each item to its row. Cross-ref `analysis.md` §1.4
  (non-standard structures) and §2.6 (M10/M11 multi-season collection).

## Jump rules

Start from any stage when requested. Infer readiness from qBit, Notion, job, and filesystem evidence. Stop when evidence is insufficient. Process multiple releases sequentially. A blocked release never blocks the batch.
Follow `references/presentation.md` for every user-facing report: Shape 1 observation, Shape 2 batch plan, Shape 3 exception question, Shape 4 close-out. Use outcome language and closed questions. Junk never surfaces.
Stage 3 is the one consolidated approval per batch: Shape 2 with the per-release table, exceptions, and rows to create. Proceed only on approval. Stage 4 deploys, then closes out in Shape 4. A user "stop" finishes at the next mutation-free point (see State rules).

### Resuming across sessions

1. Run `preflight`.
2. Run `status --source job`.
3. Locate the hold point (`verify` or `deploy`).
4. Continue Stage 3 or Stage 4 from that hold point. Do not re-bind: rebinding the same page and hash is idempotent.

### Existing-row classification

A new torrent that matches a `Done` row, or any row with existing deployed
content, never enters the autonomous chain. The agent brings the evidence to
Stage 3 first. Classification runs on mapped episode numbers from the episode
map, never on raw filename numbers. Release numbering schemes diverge
(`analysis.md` §1.1, §1.3).

| Classification | Outcome |
|---|---|
| Mapped-disjoint | Merge. Plain table row, no question |
| Mapped-full-overlap + same group + repack/v2 token | Replace. Plain table row |
| Different-group competing versions, partial overlap, or contradictory evidence | Shape 3 exception: merge, replace, or ignore |
| Duplicate torrent (same normalized title + season as a row that already has a bound job) | Do not auto-bind. Stage 3 classification with `qbittorrent files` evidence. Default: ignore (archive the torrent). User may pick replace |
| Duplicate torrent (several candidates match one row with no bound job yet) | Do not auto-bind. Stage 3 lists every candidate (hash, name, size, age). The user picks one to bind. The others archive. Default: ask again, never auto-pick |

Ignore means no bind, no re-open, and the row stays untouched. Archive the
torrent on the share. Every merge or replace selection still needs its normal
Stage 3 approval row.

## Entry and exit

| Entry point | First action | Exit | Meaning |
|---|---|---|---|
| `target` | Wait. Do not touch qBit | `WAIT_TORRENT` | `Pending`/`Todo` row exists, no torrent added yet |
| `download` / `process-completed` | Match torrent to one row. Archive the `.torrent` to `<runtime_root>/.media-curator/torrents/`. Then run `task bind`. Bind sets `Downloading` | `WAIT_MATCH` / `IGNORE_UNRELATED` | Several matching rows — ask the user. No tracked row — ignore |
| `download` sync | Join `Downloading` rows to qBit state. Run `task sync` | `WAIT_DOWNLOAD` / `BLOCK_DOWNLOAD` | qBit not complete — wait. qBit `error`/`missingFiles`, or torrent missing on an incomplete job — `task sync` writes `Blocked`. `Done` jobs keep terminal protection |
| `stage` | Copy the mapped `source_path` to media staging (`task stage`) | — | `Downloaded` already came from `task sync` evidence |
| `organize` | Inventory staging. Build episode map or movie plan. Collect exceptions for Stage 3. Run `task organize` | `WAIT_MAPPING` | Every staging video needs a map entry. An unmapped video stops organize and lists the file. Episode identity needs approval — hold for Stage 3 |
| `verify` | Run `task verify` | `BLOCK_VERIFY` | Verification failed — report and ask the user. No Notion write |
| `deploy new` | Promote the candidate into the library | `BLOCK_CONFLICT` / `BLOCK_RENAME` | Destination conflict or rename failure — report and ask the user with paths. No Notion write |
| `deploy replace` / `deploy merge` / `done` | Prepare merge or replacement after approval. Then `task sync` writes `Done` | `WAIT_REPLACE` / `DONE` / `POST_DONE` | Scope or target unapproved — ask. `Done` written. Optional scrape/Jellyfin finished |

Movies and series share one model: organize builds the candidate outside the library (`organize_output_root` or `movie_output_root`), and deploy promotes it. Judgement conditions live in `SKILL.md` and `analysis.md`. For a movie, `task verify movie <movie_output_root> --folder-name <movie folder>` verifies the candidate `<movie_output_root>/<movie-folder>` — the root plus the folder name.

## CLI response contract

Every CLI response carries a fixed `errors[]` key (empty on success, actionable English entries on failure). Exit codes are the status signal: 0 success, 1 failure or needs-decision, 2 usage.

## Services

Per-host facts live in `~/.config/media-curator/config.json` (`runtime_root`,
`qbit_root`, `qbit_mount`). `--runtime-root` overrides the config value at invocation.
Secrets live in the real environment or the share env
`<runtime_root>/.media-curator/.env`. The real environment wins.

`preflight` reports: `config.missing` lists keys with where-to-fill hints, and
`capabilities` covers `ffmpeg` always, `notion` and `qbittorrent` only with
`preflight --live`. `capabilities` never fails a run. `preflight` exits 1 when
`config.missing` is non-empty. Its message ends with `Setup incomplete. Ask
the user for: <items> before any task.` The agent asks for and completes the
missing items before any task. Missing secrets or `qbit_mount` or
`qbit_root` never stall mid-chain. `config.missing` items include hints such as
`qbit_root (config.json)` and `qbit_mount (config.json)`. Exit 0 with empty `config.missing` means fully ready.

### qBittorrent

Three optional auth layers: proxy HTTP Basic (tinyauth/nginx), then qBittorrent auth from `MC_QBIT_AUTH` (`auto | none | cookie | bearer`, default `auto`).
`auto` picks bearer when `MC_QBIT_API_KEY` exists, else cookie when both `MC_QBIT_USER` and `MC_QBIT_PASSWORD` exist, else none.
`none` refuses stray credentials.
`cookie` POSTs `username`/`password` to `/api/v2/auth/login` as `application/x-www-form-urlencoded` and reuses the `SID` cookie (qBittorrent < v5.2).
`bearer` sends `Authorization: Bearer <MC_QBIT_API_KEY>` (qBittorrent v5.2.0+/WebAPI v2.14.1+).
Proxy Basic needs both `MC_QBIT_PROXY_USER` and `MC_QBIT_PROXY_PASSWORD` and works only with cookie login: one `Authorization` header cannot carry Basic and Bearer together.
Use cookie login behind the proxy, a separate API ingress, or a proxy API-key header. Every request sends `Referer` and `Origin`. Env: `MC_QBIT_URL` plus the variables above.

```bash
media-curator qbittorrent list
media-curator qbittorrent list --complete
media-curator qbittorrent export <hash> <path> [--archive-dir <dir>] [--dry-run]
media-curator qbittorrent files <hash>
media-curator status --source job --runtime-root <runtime-root>
```

Join `Downloading` rows to qBittorrent state with `status --source all` (it
lists matched and unmatched rows and torrents). Unmatched pairs with fuzzy
titles (romaji ↔ kanji, subtitle names) are agent judgment: verify with provider
title research before claiming a match. Never bind on a fuzzy match without the
Stage 3 pair listed.

`qbittorrent list` returns each torrent's `content_path` and `save_path` — qBit's
own view of the release path. `save_path` is per-category evidence only. The
agent composes this host's `source_path` before any file operation (`formats.md`):
`source_path = qbit_mount + (content_path − qbit_root)`. `qbit_root` and
`qbit_mount` live in `config.json`, seeded by `init --qbit-root` and
`init --qbit-mount`. A `content_path` that does not start with `qbit_root` is
outside the mapped root — stop and report. The qBit-side path never enters job
state.
`qbittorrent export --archive-dir <dir>` writes
`<archive-dir>/<hash12>.torrent`. Use
`<runtime_root>/.media-curator/torrents/` as the archive directory. That path is
the only torrent history location.
`status --source` is a source selector (`all`, `notion`, `qbittorrent`, `job`),
not a filesystem path. Complete states: `uploading`, `stalledUP`, `forcedUP`,
`queuedUP`, `pausedUP`, `stoppedUP`. Require `progress == 1` and `completion_on > 0`.

### Notion

REST only. Base URL `https://api.notion.com`. Every request sends `Notion-Version: 2026-12-01`.
Credentials: `MC_NOTION_TOKEN` and `MC_NOTION_DATA_SOURCE_ID` from the real environment or the share env (`<runtime_root>/.media-curator/.env`).
Database `428494c3-1912-81c9-bc35-000b5d0b5b22`. Data source `collection://428494c3-1912-81c9-bc35-000b5d0b5b22`.
The client retries 429 and 5xx responses 3 times with exponential backoff.

| Property | Type | Values |
|---|---|---|
| `Name` | Title | User-provided target name |
| `Status` | Select | `Pending`, `Todo`, `Downloading`, `Downloaded`, `Organizing`, `Done`, `Blocked` |
| `Season` | Number | Series season. Blank for movies |
| `Release Year` | Number | Season release year for TV, movie release year for movies. Blank when unknown. Not `series.year` |
| `Notes` | Rich text | User-owned notes |
| `Destination` | Select | User-defined folder name. A release goes to `<runtime_root>/<Destination value>`. Never the Jellyfin kind. `notion list` emits row key `destination` |
| `TMDB ID` | Number | Show id for series, movie id for movies. Never a season or episode id. Blank when ambiguous |
| `Torrent Name` | Text | Append-only torrent names, one per bound torrent. `task sync` writes it |

`Name`, `Destination`, `Season`, `Release Year`, `TMDB ID`, and `Notes` are user-owned.
Only `task sync` (evidence) and `notion set-status` (judgment) write `Status`.
Only `task sync` writes `Torrent Name`, append-only. Existing lines are never
rewritten. The database has no `Context` or `Torrent 檔案` property.

| Command | Endpoint | Writes |
|---|---|---|
| `notion list [--status <Status>] [--destination <value>] [--limit N]` | `POST /v1/data_sources/{MC_NOTION_DATA_SOURCE_ID}/query` | — |
| `notion set-status <page-id> Downloading\|Organizing` | `PATCH /v1/pages/{page-id}`, `Status` select | judgment status |
| `notion row-create --title <t> --destination <value> [--season N] [--year N] [--tmdb-id N]` | `POST /v1/pages`, parent data source | one row after dry-run + approval. Defaults `Status` to `Todo` |
| `task sync` | `PATCH /v1/pages/{page-id}`, `Status` select and `Torrent Name` rich text | evidence status, append-only torrent names |

`task sync` safe transitions:

| Evidence | Action |
|---|---|
| qBit complete + `Todo`/`Downloading` | `Downloaded` |
| Job `done` + verification passed + row not `Blocked`/`Done` | `Done` |
| qBit `error`/`missingFiles`, or missing torrent on an incomplete job + row not `Blocked`/`Done` | `Blocked` (reason: torrent no longer in qBit). `Done` jobs keep terminal protection |
| `Blocked` + fresh qBit evidence that the fault is gone | clear to the applicable evidence status |
| `Done` + NEW hash job | Re-open to `Downloaded` when the new torrent is complete, else `Downloading`. Append the re-open record to the new job history |
| Missing row or torrent | Zero matches: ask the user for Destination, release year, and TMDB id, then propose row creation. Multiple matches: ask, stop. Never create a row silently |
| Notion `Done` | Never overwritten without a new hash job. A re-open writes only the new job history |
| Bound job `qbit_name` | Append each missing name as one new line in `Torrent Name`. Never rewrite existing lines |

### Manual scraper and Jellyfin

- Manual scraper: user-run metadata tool, optional after `Done`. The CLI never
  calls it. NFOs already carry the authoritative season and episode numbers,
  so a scraper pass cannot renumber the release.
- Jellyfin: optional after `Done`. May be triggered by the agent or the user.
  Do not block `Done` on Jellyfin results.

## Deploy

Supports local filesystem, SMB or network mount exposed as a normal filesystem
path, and Windows, macOS, or Linux agent hosts. Required paths: `source_path`,
`staging_root`, `candidate_root` (outside the active Jellyfin library),
`runtime_root`, and the destination path. One rule everywhere:
destination path = `<runtime_root>/<Destination value>`. See `formats.md`.
A missing folder `<runtime_root>/<Destination>` is a stop — report it. Notion
setup: REST per
§Services. Share database `428494c3-1912-81c9-bc35-000b5d0b5b22` with the
integration or reads and writes fail. Tokens stay in the real environment or the share env. Never in
prompts, job state, or Notion properties.

Transfer rules:

- qBittorrent to staging: `copy` into `<name>.part`, then atomic same-directory rename to the final name. Never delete the qBittorrent source.
- Staging is restart-safe: skip an existing final file with the same size, reject a different size, delete leftover `.part` files and re-copy them. A free-space pre-flight refuses a copy that cannot fit. Refuse case-fold collisions.
- Organize refuses to run while any `.part` file remains in staging.
- Organize fails closed: every video under staging needs an episode-map entry. An
  unmapped video stops organize and lists the file.
- Organize re-run: an existing destination with the same size skips
  (`already_placed`). The re-run re-pairs its subtitles and fixes a missing NFO.
- Organize within the media filesystem: `move` by default. `copy` is optional with a free-space pre-flight.
- Stop when rename fails. Report the failure and ask the user. Do not write Notion `Blocked`.

### Deploy new

```bash
media-curator task deploy new --candidate-root <item> \
  --destination-root <library-target> --job <job.json> [--dry-run]
```

- Movies and series share one model: organize builds the candidate outside the
  library (`<organize_output_root>/<series dir>` or
  `<movie_output_root>/<movie folder>`), and deploy new promotes it.
- `destination_root` is the final library path and must not exist.
- The new library folder name is the agent's proposal. The user approves it in
  the deploy dry-run.

### Deploy replace

```bash
media-curator task deploy replace --candidate-root <item> \
  --target-root <existing-target> --scope season --season <n> \
  --job <job.json> [--delete]
```

Always pass `--scope`: `season` for a TV season folder, `series` for a
whole-folder swap.

Season scope:

- Destination season folder **exists** → backup + swap: rename the target
  season folder to `.backup-YYYYMMDD-HHMMSS`, then rename the candidate season
  folder into its place.
- Destination season folder **missing** → **pure add**, no backup. Promote the
  candidate season folder into `target_root/Season {n:02d}` (zero-padded).
  Dry-run reports `backup = null` plus "pure add, no backup".
- Inheritance (season scope): copy missing episode NFOs and artwork from the
  target into the candidate before the swap. Match them by the same relative
  path inside the swapped season. The CLI does **not** perform show-level
  inheritance (`tvshow.nfo` and root artwork). The target show root is never touched.
- Roll back a failed promotion to the target when possible.

Series scope (explicit approval required, whole-show swap): the candidate
replaces the entire show folder. Backup + swap as above. All missing-file rules
apply across the whole show tree.

`--delete` deletes nothing. It permits a replacement when the candidate lacks
files the target has. The CLI moves those target-unique files into the backup
and never deletes them. Backups are never deleted automatically. Without
`--delete`, the CLI refuses a candidate that lacks target files before any
write. Lossy replacement is a Manual judgement (analysis.md matrix group 5):
present the diff evidence and ask the user. Report-only, no Notion write.

### Deploy merge

```bash
media-curator task deploy merge --candidate-root <item> \
  --target-root <existing-target> --season <n> \
  --job <job.json> [--dry-run]
```

- Season scope only. Use `deploy merge` for the second or later torrent of one
  row (split season).
- The command compares the candidate season folder with the existing library
  season folder.
- It moves only the files the destination lacks. Same-size duplicates skip.
- A different-size file at the same relative path is a collision. A collision
  stops the run before any write.
- `deploy merge` never deletes or overwrites a file. It keeps no backup, because
  it writes only missing paths.
- A re-run is idempotent: files already present with the same size skip.
- A missing destination season folder refuses the command. The error says
  to use `deploy replace` for a pure add.
- The deploy gates are identical: `verify_status == "passed"` and user
  approval. A successful merge advances stage to `done`, then `task sync`
  writes `Done`.
- The dry-run reports counts `{move, skip_same_size, collision}`, the collision
  paths, and the note `no backup; nothing deleted or overwritten`.

Rules: every deploy requires user approval. The dry-run JSON is the plan. Whole-series replacement needs explicit approval.
Require `verify_status == "passed"`. Prefer the Notion `TMDB ID` for target identity. If blank, use the single exact local NFO id.
Normalized title + Jellyfin kind (release structure) + `Season` decide scope. Year is a tie-breaker only. Keep the generated backup until the user explicitly deletes it.

### Recovery and inspection

- `task deploy finalize --job <job.json> --candidate-root <p> --destination-root <p>`: after a crash, reports deploy state (`intact`, `backed_up`, `promoted`, `promoted_pure_add`, `ambiguous`). Advances stage to `done` only when state is `promoted`/`promoted_pure_add`, stage is at least `verify`, and `verify_status == "passed"`. Anything else is report-only, exit 1. `promoted_pure_add` keys on job history entry `deploy_replace_pure_add` for that destination. No match means `ambiguous`, always agent-mediated.
- `diff <a_root> <b_root>`: read-only release comparison (path set, size, role). Verdict `duplicate`/`different_release`/`superset`/`subset`. No hashing. Never binds a job.
- `probe <file>` / `frames <file>`: ffprobe facts and fixed-position frame extraction (optional external binaries) feeding the specials matching ladder (`analysis.md` §1.5) and the embedded-sub three-state label.
- `qbittorrent files <hash>`: per-file path/size/priority with selected/total summary (partial-download detection, P3).

## Next-step suggestions

`Downloading` and `Blocked` are the in-flight statuses to scan. Start from these rows, then join each one to its qBittorrent state with `status --source all`.
Propose one next step per row in outcome language only — never a command name. Every suggestion waits for user approval before any write.
`Todo` and `Pending` rows are not in flight: skip them unless the user asks.

| Observed | Suggest |
|---|---|
| `Downloading`, qBit complete | Stage the release and build the episode plan |
| `Downloading`, qBit still downloading | Wait. Report progress only |
| `Downloading`, qBit errored, `missingFiles`, or torrent missing | Mark the release `Blocked` and show the qBit fault |
| qBit complete, no `Downloading` row matches | Ask for Destination, release year, and TMDB id to propose a row |
| Multiple candidate matches | Ask which row or torrent to use |
| `Downloaded`, staging present | Build the episode plan |
| `Organizing`, candidate organized | Verify the organized candidate |
| `Organizing`, verify passed | Deploy after your approval |
| `Blocked` | Show the qBittorrent evidence and ask what to do |
| `Done` | Nothing to do. Offer optional manual scrape or Jellyfin steps |
