---
name: media-curator
description: Use when organizing downloaded movies or series for Jellyfin, matching qBittorrent torrents to Notion release rows, staging completed downloads, fixing episode or Season 00 numbering with NFOs, replacing an existing show folder, or updating media release status. Trigger on media organization, episode mapping, Jellyfin, qBittorrent, NFO, or Notion media tracker requests.
---

# Media Curator

## Workflow

Every task starts here. One step runs before any task:

1. **Run `preflight` (read-only). Follow its `message`. Exit 0 means ready.**
   Before running `init`, read `references/init.md` — it fully owns the init
   instruction.

   `CONTEXT.md` at `<runtime_root>/.media-curator/CONTEXT.md` is the
   adaptation layer between the fixed skill/CLI foundation and this user's
   environment: the library layout, schema quirks, and preferences no one
   can foresee. The skill carries none of it. Read it fully. Maintain it
   while working. Append user corrections, preferences, library quirks, and
   non-obvious context as one dated line each. Never delete — mark it
   superseded. User-stated rules land only after explicit confirmation.
   Fold old entries into `CONTEXT.archive.md` past ~150 lines.

Then branch on the request:

- **Explicit instruction.** Run the matching stage (§Stages). Collect only
  the missing inputs listed below. Command shapes live in §Tasks.
- **No explicit instruction.** Observe read-only. List the in-flight rows
  with `notion list --status Downloading` and the rows left `Blocked`, then
  look up each row's torrent in `qbittorrent list`. Report each row with
  its qBit state. Write nothing. Suggest one next step from the observed
  state, using `references/workflow.md` (§Next-step suggestions). Wait for
  approval before any write.

References load on demand:

- `references/init.md` — init instruction: CLI vs agent split, CONTEXT.md
  fill flow. Read before any `init` run.
- `references/formats.md` — data shapes: paths, job file, episode map,
  mapping notes, split and rename plans, subtitles, media layout.
- `references/workflow.md` — flow behavior: status↔stage↔task table,
  services, deploy semantics, next-step suggestions.
- `references/analysis.md` — judgment knowledge: numbering schemes, junk
  vocabulary, specials ladder, case matrix M01–M20.

## Invocation

Run `media-curator <command>` — an installed CLI, not a repo script. Install
and invocation options live in `scripts/README.md`. `--help` on any command
is the authoritative usage. All output is JSON. Exit codes: 0 success, 1
failure or needs-decision, 2 usage. Every filesystem-mutating command
supports `--dry-run`. The dry-run JSON is the plan. Apply only after user
review.

## Inputs

Collect only missing values:

- Notion row URL or page ID.
- Requested task: `sync`, `stage`, `organize`, `nfo`, `verify`, `deploy`.
- `source_path`: the release path this host can open. `qbittorrent list`
  returns each torrent's `content_path` — map that to the CLI view. The
  qBit-side path never enters job state.
- `runtime_root` (the share root) and `library_root`, resolved from the
  row's `Destination` value through the `library_root/<Destination value>`
  entries in the runtime `CONTEXT.md` Environment block. Those entries are
  share-relative. Compose absolute paths at runtime as
  `<this host's mount (MC_RUNTIME_ROOT)> + <relative path>` — never copy
  an absolute path out of CONTEXT.md. A `Destination` value may span
  several roots only when the user says so. The first is the default
  destination for new deployments. All roots are the search space for
  locating existing items. Never the bare share root. An unmapped
  `Destination` value is a stop condition.
- TMDB ID when known — show id for a series release, movie id for a movie
  release, never a season id. Provider research before staging. Local NFO
  matching applies only after organize or for replace verification.
- `發佈年份` when a provider states it — the season release year for TV.
  Never guess it.
- Replacement scope and target folder when applicable.

## Environment

Env files never live inside the skill package — upgrades replace the
package. Recommended default: place `.media-curator/` (runtime data)
under the library root — the media share root. `init` seeds both files
when absent and never overwrites. The
location is the user's choice at init. `MC_ENV_FILE` overrides it. The
per-host home file `~/.config/media-curator/.env` holds only
`MC_RUNTIME_ROOT=<this host's mount of the share root>`. The shared file
`<runtime_root>/.media-curator/.env` holds secrets and endpoints only. It
never holds `MC_RUNTIME_ROOT`. Load order: real environment >
`MC_ENV_FILE` > CWD `.env` > home file > share file. Earlier sources win.
Variable names live in the packaged `templates/env.sample`. Notion is REST
only, called by the CLI with `Notion-Version: 2026-12-01` — agents never
build REST payloads or pass tokens elsewhere.

## Runtime state ownership

- The CLI is the sole writer of `job.json` at
  `<runtime_root>/.media-curator/jobs/<job_id>/job.json` — a join record
  of Notion page, qBit hash, paths, and stage ladder. Never hand-edit it.
  A wrong runtime root is an error, never an empty success.
- Bind with `task bind`, advance with task commands, always pass `--job`.
  The agent supplies judgment inputs only: page ID, hash, path mapping,
  and `episode-map.json`.

## Global rules

- Process one release at a time. Dry-run before every filesystem mutation.
- Never delete torrents, source files, or backups. Never overwrite a
  destination conflict.
- Stop on ambiguous episode identity or replacement target.
- NFO and artwork placement follows `references/formats.md`
  (§Media layout). Only unknown files go to `EXTRA/`.

## Tasks

Command shapes for one-pass execution. They save flag-rediscovery
round trips (`--help` stays the full usage source). Every
filesystem-mutating command takes `--dry-run` (§Invocation).

```bash
preflight
init --runtime-root <runtime-root> [--library-root <Destination value>=<path>]... [--live]
status --notion-status <status> --qbit-state <state> --source all|notion|qbittorrent|job
qbittorrent list --complete
qbittorrent export <hash> release.torrent --dry-run
qbittorrent files <hash>
notion list --status Todo --destination <value>
notion set-status <page-id> Downloading|Organizing|Verifying --dry-run
notion set-context <page-id> --file context.txt --dry-run
notion attach-torrent <page-id> release.torrent --dry-run
notion row-create --title <t> --destination <value> [--season N] [--year N] [--tmdb-id N] --dry-run
inventory <path>
probe <file>
frames <file> --at 25,50,75 --out <dir>
diff <a_root> <b_root>
task bind --runtime-root <runtime-root> --library-root <library-root> \
  --qbit-hash <hash> --notion-page <page-id> --source-path <source-path> \
  --qbit-name <torrent-name> [--staging-root <staging-root>] \
  [--job-suffix <slug>] --job <job.json> --dry-run
task sync --job <job.json> --dry-run
task stage --source-path <source-path> --staging-root <staging-root> \
  --job <job.json> --dry-run
task split <staging_root> --plan <split-plan.json> [--copy] --dry-run
task organize series <staging_root> <organize_output_root> \
  --mapping <episode-map.json> [--transfer move|copy] [--force-nfo] [--no-nfo] \
  --job <job.json> --dry-run
task organize movie <staging_root> <movie_output_root> \
  --folder-name <movie-folder> [--main-video <name>] --job <job.json> --dry-run
task nfo <candidate_root> --mapping <episode-map.json> --job <job.json> \
  [--force] --dry-run
task verify series <candidate_root> --mapping <episode-map.json> --job <job.json>
task verify movie <candidate_root> --folder-name <movie-folder> --job <job.json>
task subtitles series <staging_root> <candidate_root> \
  --mapping <episode-map.json> --job <job.json> --dry-run
task subtitles movie <staging_root> <candidate_root> \
  --folder-name <movie-folder> --job <job.json> --dry-run
task subtitles resolve <staging_root> --plan <rename-plan.json> --dry-run
task deploy new --candidate-root <item> --destination-root <library-target> \
  --job <job.json> --dry-run
task deploy replace --candidate-root <item> --target-root <existing-show> \
  --scope season --season <n> --job <job.json> [--delete] --dry-run
task deploy finalize --job <job.json> --candidate-root <item> \
  --destination-root <library-target> --dry-run
```

Command facts the help does not carry:

- `task sync` is the only writer of the evidence statuses `Downloaded`,
  `Done`, `Blocked`. `notion set-status` writes only the judgment statuses
  `Downloading`, `Organizing`, `Verifying`. `Context` uses
  `notion set-context`. `Torrent 檔案` uses `notion attach-torrent`. Make
  no other Notion write. Never write `備注`. `Done` is re-opened only by a
  NEW hash bound to the row (a re-release). `task sync` then appends a
  redownload remark to `Context`. The status↔stage↔task table
  lives in `references/workflow.md`.
- `task bind` without `--staging-root` derives
  `<runtime_root>/.media-curator/staging/<job_id>/`. Multi-item releases:
  create rows and attach the `.torrent` first, apply `task split`, then
  bind one job per item with `--staging-root <staging>/_items/<name>` and a
  distinct `--job-suffix`.
- `task deploy` needs user approval every time. Deploy requires
  `verify_status == "passed"`. Use season-scope replacement by default.
  Whole-series replacement needs explicit approval. `--delete` deletes
  nothing: it permits a replacement whose candidate lacks files the target
  has. Target-unique files land in the backup. A missing destination
  season folder is a pure add — the dry-run says so. Keep the generated
  backup until the user deletes it.
- `task deploy finalize` advances to `Done` only when the state is
  `promoted`/`promoted_pure_add`, the stage is at least `verify`, and
  `verify_status == "passed"`. Every other state is report-only.
- `task organize movie` with several videos needs `--main-video <name>`
  from the agent. Every other video goes to `EXTRA/`. No flag is a stop
  condition. When asking the user: others under 40% of the largest are
  plausibly extras. Comparable sizes are competing versions.
- `task verify series` stops on missing video, missing NFO, or NFO
  mismatch. `task verify movie` verifies only the folder and video count.
  Success records `verify_status = "passed"`.

## Stages

1. **Match torrent to row.** Match `名稱`＋`季度` against
   `qbittorrent list`. Auto-link only a single high-confidence match.
   Multiple matches: ask. Zero matches: report the torrent, ask the user
   for `Destination`, release year, and TMDB id, then propose row
   creation — never create a row silently. Multi-item releases get one row
   per item (`row-create` sets `Status = Todo`). Apply `notion row-create`
   only after user approval. Export and attach the `.torrent` (max 20 MB),
   then bind (§Tasks). Set `狀態 = Downloading` after approval.
2. **Sync status.** Run `task sync`. Judgment-status writes use
   `notion set-status` (§Tasks).
3. **Stage completed download.** Verify the qBit state is complete. For a
   partial selection, `qbittorrent files <hash>` lists per-file priority
   with a selected/total summary. Record the facts in `Context` and ask
   the user for intent. `task sync` still writes `Downloaded` for a
   completed selection. Preview and apply `task stage`, then run
   `task sync`. Skip staging when the user already moved the files.
   Multi-item releases: after `task split`, one bind/organize per item
   with `--staging-root <staging>/_items/<name>` (order in §Tasks).
4. **Map episodes.** `inventory <staging_root>` first. Build
   `episode-map.json` per `references/formats.md` (§Episode map). Fill
   `series.original_language` (ISO 639-1) from the provider. Follow the
   specials ladder in `references/analysis.md` (§1.5). Record evidence —
   source URLs, title, release date, sequence, confidence — and approval
   flags per item in `mapping-notes.json` beside the map
   (`references/formats.md` §Mapping notes). `probe`
   and `frames` supply runtime and visual evidence, degrading gracefully
   without ffmpeg. Every episode number needs evidence. No TMDB listing
   for an offset means the number would be fabricated: leave the file
   unmapped and flag it. Files of a different show never enter the map —
   one map is one series. If provider facts leave the numbering choice
   open (season-relative vs absolute), flag it for the user. The user
   approves Season 00, absolute conversions, merged episodes, and
   low-confidence mappings. Set `狀態 = Organizing` after approval.
5. **Organize, NFO, verify.** Organize preserves video filenames. Series
   episodes land under `Season NN/`, specials under `Season 00/`. The
   movie folder keeps its given name. This layout is scraper preparation:
   episode NFOs beside their videos carry the authoritative season and
   episode numbers, so a scraper pass cannot renumber the release.
   `episode-map.series.year` is the show year. Notion `發佈年份` is the
   season or movie release year — never copy one into the other. NFO
   fixes: run `task nfo` to fill gaps or apply an approved mapping
   correction (`--force` only then). NFO updates never advance the stage.
   Organize places torrent-native subtitles beside matched videos with a
   normalized locale tag. Vobsub pairs move as one unit. Collisions land
   in `subtitle_collisions`, never auto-suffixed. The CLI flags a release with no
   subtitles at all in `subtitle_states` and records it in
   `Context` — never a `Done` blocker. Full rules:
   `references/formats.md` (§Subtitles). Run `task sync` after applying.
   The organize output root (series and movie alike) is a candidate area
   outside the library — recommended default
   `<runtime_root>/.media-curator/organized/<job_id>/`. `candidate_root`
   is `<output root>/<series dir>` or `<output root>/<movie-folder>`.
   `task deploy new` moves it into the library. Set
   `狀態 = Verifying` right after applying the organize run.
6. **Deploy.** Preview, approve, apply `task deploy` (§Tasks gates).
   Crash recovery uses `task deploy finalize`. `diff <a_root> <b_root>`
   compares two trees to find duplicates or replacements. Deploy
   mechanics: `references/workflow.md` (§Deploy). Judgment matrix:
   `references/analysis.md` (Part 2).
7. **Done.** Write the agreed `Context` block — job ID, stage, paths,
   evidence, result — with `notion set-context <page-id> --file
   context.txt --dry-run`. It replaces the whole property: write only
   that block, never `備注`. Verify `task sync` reports `Done` with no
   pending transition. Report release name, destination, episode range,
   extras count, and replacement result. Offer an optional manual scraper
   pass and an optional Jellyfin scan.

## Auxiliary subtitles (out of scope)

Missing external subtitles never block, and the agent never searches for
subtitles. The standalone `task subtitles` commands (§Tasks) place
user-supplied subtitles. `task subtitles resolve` renames one of a
collision pair after the user approves keeping both. Token order and plan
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
