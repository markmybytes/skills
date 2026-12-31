---
name: media-curator
description: Use when organizing downloaded movies or series for Jellyfin, matching qBittorrent torrents to Notion release rows, staging completed downloads, fixing episode or Season 00 numbering with NFOs, replacing an existing show folder, or updating media release status. Trigger on media organization, episode mapping, Jellyfin, qBittorrent, NFO, or Notion media tracker requests.
---

# Media Curator

## Workflow

Every session starts here. One step runs before any task:

1. **Run `preflight` (read-only). Follow its `message`. Exit 0 means ready.**
   Before running `init`, read `references/init.md` — it fully owns the init
   instruction. When the state is `no_runtime_root`, go straight to the
   user with the two questions (new root or existing, then this host's
   share-root path). Never search the host's drives or folders for an
   existing root.

   `CONTEXT.md` at `<runtime_root>/.media-curator/CONTEXT.md` is this
   user's memory file. It holds the `Ignored` list and dated notes.
   `Ignored`: torrent or show names the user marked once — never ask
   about them again. This covers long-standing private-tracker
   membership torrents. Notes: user corrections, preferences, library
   quirks, one dated line each. Read the file fully at
   session start. Append new lessons as one dated line each. Never
   delete — mark it superseded. User-stated rules land only after
   explicit confirmation.

Then branch on the request:

- **Explicit instruction.** Run the matching stage (§Stages). Collect only
  the missing inputs listed below. Command shapes live in §Tasks.
- **No explicit instruction.** Observe read-only (`notion list --status
  Downloading` + `Blocked` rows, joined with `qbittorrent list`), then
  report in Shape 1 (`references/presentation.md`). Suggest one next step
  in outcome language. Write nothing until the user answers.

References load on demand:

- `references/init.md` — init instruction: CLI vs agent split, CONTEXT.md
  fill flow. Read before any `init` run.
- `references/formats.md` — data shapes: paths, job file, episode map,
  mapping notes, split and rename plans, subtitles, media layout.
- `references/workflow.md` — flow behavior: status↔stage↔task table,
  services, deploy semantics, next-step suggestions.
- `references/analysis.md` — judgment knowledge: numbering schemes, junk
  vocabulary, specials ladder, case matrix M01–M22.
- `references/presentation.md` — how the agent shapes every user-facing
  report and question. Follow it for every turn that shows the user
  anything.

## Invocation

The CLI is the Python package in the skill folder's `scripts/` directory.
Run its `media-curator` entry point from `scripts/` with any runner:

```bash
uv run --project . media-curator <command>   # uv
python -m media_curator <command>            # plain python
media-curator <command>                      # on PATH after pip install -e .
```

Examples in this skill show only `<command>`.
`--help` on any command is the authoritative usage. All output is JSON.
Exit codes: 0 success, 1 failure or needs-decision, 2 usage. Every
filesystem-mutating command supports `--dry-run`. The dry-run JSON is the
plan. Dry-runs are the agent's validation artifacts — the user sees only
the Stage 3 plan.

## Inputs

Collect only missing values:

- Notion row URL or page ID.
- Requested task: `sync`, `stage`, `organize`, `nfo`, `verify`, `deploy`,
  or "process completed releases".
- `source_path`: the release path this host can open. `qbittorrent list`
  returns each torrent's `content_path` and `save_path`. From
  `~/.config/media-curator/config.json`, compose
  `source_path = qbit_mount + (content_path − qbit_root)`. `qbit_root` is
  the qBit-side download root (`/downloads`). Never strip `save_path` —
  it is per-category (`/downloads/bd`) and drops the subfolder. Stop and
  report a torrent whose `content_path` does not start with `qbit_root`:
  it lives outside the mapped root. Never copy the composed
  absolute path into any shared file. Job state stores it once at bind,
  tied to this host.
- `library_root`: single library root. The destination folder is
  `<runtime_root>/<Destination value>` — one rule, derived. The folder
  name is the `Destination` value itself. A missing destination folder is
  a stop condition.
- TMDB ID when known — show id for a series, movie id for a movie, never
  a season id. Provider research before staging. Local NFO matching
  applies only after organize or for replace verification.
- `Release Year` when a provider states it — the season release year
  for TV. Never guess it.
- Replacement scope and target folder when applicable.

## Environment

Env and config files never live inside the skill package — upgrades
replace the package. Recommended default: place `.media-curator/`
(runtime data) under the library root — the media share root. `init`
seeds both homes when absent. It never overwrites. The per-host config
`~/.config/media-curator/config.json` is JSON with three keys.
`runtime_root`: this host's mount of the share root. `qbit_root`: the
qBit-side download root (e.g. `/downloads`). `qbit_mount`: this host's
mount of that root. No environment variable
overrides them. The `--runtime-root` flag overrides at invocation only.
The shared file `<runtime_root>/.media-curator/.env` holds secrets and
endpoints only. It never holds per-host paths. Secrets never flow
through chat: the agent points at the file and line to add. The user
types them there. Load order: real environment, then share file.
Earlier sources win. Variable names live in the packaged
`templates/env.sample`. Notion is REST only, called by the CLI with
`Notion-Version: 2026-12-01` — agents never build REST payloads or pass
tokens elsewhere.

## Runtime state ownership

- The CLI is the sole writer of `job.json` at
  `<runtime_root>/.media-curator/jobs/<job_id>.json` — a join record of
  Notion page, qBit hash, paths, and stage ladder. Never hand-edit it. A
  wrong runtime root is an error, never an empty success.
- Bind with `task bind`, advance with task commands, always pass `--job`.
  The agent supplies judgment inputs only: page ID, hash, path mapping,
  and `episode-map.json`.
- One row may carry several torrents (split seasons): one job per torrent
  with a distinct `--job-suffix`. `task sync` aggregates their evidence.
  The first torrent deploys `new`. Later ones deploy `merge`. One torrent
  matching several rows is a stop condition.

## Global rules

- Releases process sequentially — never two mutations on the share at
  once. A blocked release never blocks the batch. When the user says
  stop, finish at the next mutation-free point. Job state already lives
  on disk. Report Shape 1 with a resume pointer.
- The approval set is exactly three: row creation, exception mappings
  (Season 00, absolute conversions, cross-show material, low confidence,
  competing versions), and deploy. Everything else runs without asking.
- Present every user-facing report and question in the fixed shapes of
  `references/presentation.md`. Closed questions only.
- The agent never delegates its expertise to the user. Junk, NCOP, menu,
  and CD classifications stay internal (one junk count per release in the
  Stage 3 table). Specials research produces a proposal with evidence.
  The user reviews the proposal, not the reasoning.
- Never delete torrents, source files, or backups. Never overwrite a
  destination conflict.
- Stop on ambiguous episode identity or replacement target.
- NFO and artwork placement follows `references/formats.md`
  (§Media layout). Only unknown files go to `EXTRA/`.

## Tasks

Command shapes for one-pass execution. They save flag-rediscovery
round trips (`--help` stays the full usage source). Every
filesystem-mutating command takes `--dry-run`.

```bash
preflight [--live]
init --runtime-root <runtime-root> [--live]
context init --file <CONTEXT.md> [--note <line>]...
status --notion-status <status> --qbit-state <state> --source all|notion|qbittorrent|job
qbittorrent list --complete
qbittorrent export <hash> release.torrent --dry-run [--archive-dir <dir>]
qbittorrent files <hash>
notion list --status Todo --destination <value>
notion set-status <page-id> Downloading|Organizing --dry-run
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
task verify movie <movie_output_root> --folder-name <movie-folder> --job <job.json>
task subtitles series <staging_root> <candidate_root> \
  --mapping <episode-map.json> --job <job.json> --dry-run
task subtitles movie <staging_root> <candidate_root> \
  --folder-name <movie-folder> --job <job.json> --dry-run
task subtitles resolve <staging_root> --plan <rename-plan.json> --dry-run
task deploy new --candidate-root <item> --destination-root <library-target> \
  --job <job.json> --dry-run
task deploy replace --candidate-root <item> --target-root <existing-show> \
  --scope season --season <n> --job <job.json> [--delete] --dry-run
task deploy merge --candidate-root <item> --target-root <existing-show> \
  --season <n> --job <job.json> --dry-run
task deploy finalize --job <job.json> --candidate-root <item> \
  --destination-root <library-target> --dry-run
```

Command facts the help does not carry:

- `task sync` is the only writer of the evidence statuses `Downloaded`,
  `Done`, `Blocked`. It appends `Torrent Name` lines: one line per bound
  torrent, from the job's torrent name. Existing lines are never
  rewritten. `notion set-status` writes only the judgment statuses
  `Downloading`, `Organizing`. The agent writes them at the
  trigger points in the `references/workflow.md` status table:
  `Downloading` at bind. `Organizing` after the organize run applies.
  After verify passes the row stays `Downloaded` until `Done`.
  `qbittorrent export --archive-dir` archives the `.torrent` to
  `<runtime_root>/.media-curator/torrents/<hash12>.torrent`. Nothing
  torrent-related attaches to Notion. There is no `Context` property.
  Make no other Notion write. Never write `Notes`. `Done` is re-opened only
  by a NEW hash bound to the row (a re-release). The redownload record
  lands in the new job's history. The status↔stage↔task table lives in
  `references/workflow.md`.
- `task bind` without `--staging-root` derives
  `<runtime_root>/.media-curator/staging/<job_id>/`. Multi-item releases
  (different works in one torrent): rows and jobs first, apply
  `task split`, then bind one job per item with
  `--staging-root <staging>/_items/<name>` and a distinct `--job-suffix`.
- `task deploy` needs user approval every time (Stage 3). Deploy requires
  `verify_status == "passed"`. `replace` takes `--scope`: `season` for a
  TV season folder, `series` for a whole-folder swap. `--delete` deletes
  nothing: it permits a replacement whose candidate lacks files the target
  has. Target-unique files land in the backup. A missing destination
  season folder is a pure add — the dry-run says so. `merge` moves the
  files the existing destination season lacks (split season, later
  torrent). It never deletes or overwrites. It needs no backup. Same-size
  duplicates skip. Different sizes stop. Keep every generated backup
  until the user deletes it.
- `task deploy finalize` advances to `Done` only when the state is
  `promoted`/`promoted_pure_add`, the stage is at least `verify`, and
  `verify_status == "passed"`. Every other state is report-only.
- `task organize movie` with several videos needs `--main-video <name>`
  from the agent. Every other video goes to `EXTRA/`. No flag is a stop
  condition. When asking the user: others under 40% of the largest are
  plausibly extras. Comparable sizes are competing versions — a Stage 3
  exception with size evidence.
- `task verify series` stops on missing video, missing NFO, or NFO
  mismatch. `task verify movie` verifies only the folder and video count.
  Success records `verify_status = "passed"`.

## Stages

0. **Set up (once per host).** `init --runtime-root` seeds the runtime
   tree. The user hand-edits secrets in the share env file. The agent
   points at file and line. Secrets never flow through chat. Ask for
   THREE path facts in ONE turn. First: this host's share-root mount
   (new or existing runtime root). Second: the qBit-side download root
   (e.g. `/downloads`). Third: this host's mount of it. Seed all with
   one command:
   `init --runtime-root <path> --qbit-root <path> --qbit-mount <path>`.
   `context init`
   writes the CONTEXT.md skeleton. When preflight reports
   `config.missing`, ask for the missing items before any task —
   missing secrets or mounts never stall mid-chain. This is the only
   time the user fills anything.
1. **Observe.** `preflight`, then Shape 1 report: one-line state, per-
   release rows, at most one question.
2. **Process (autonomous chain).** "Process completed torrents" or named
   releases. For each release, sequentially: match `Name`＋`Season` against
   `qbittorrent list`. Single high-confidence matches auto-link. Zero
   matches and multiple matches become Stage 3 items. A candidate whose
   normalized title + season matches a row that already has a bound job
   is a duplicate suspicion. No auto-bind: straight to Stage 3 with qBit
   files evidence. Default: ignore and archive. Then `task bind` →
   `task sync` → `task stage` (skip when the user already moved the
   files) → `inventory`. Build `episode-map.json` per
   `references/formats.md` (§Episode map) and `references/analysis.md`
   (§1.5 ladder). High-confidence items pass silently. Collect exceptions
   for Stage 3 — every episode number needs evidence. If no TMDB listing
   exists for an offset, the file stays unmapped. Files of a different
   show never enter the map. Then `task organize` (layout is scraper
   preparation: episode NFOs beside videos carry the authoritative season
   and episode numbers) → `task verify` → HOLD. Report progress in Shape 1
   between long copies. Record a failed release with its reason and skip
   it — the batch continues.
3. **Gate (one approval per batch).** Present Shape 2: the per-release
   table (match pair, episode ranges, junk count, subs flag, new folder
    name, action). Add the exceptions table and the rows to create.
   Multi-season single torrents split per season here: one item per
   season folder, one bind per season row (`Season` rows share the show's
   TMDB id). `Release Year` is
   the season or movie release year. `episode-map.series.year` is the
   show year — never copy one into the other. Proceed only on approval.
4. **Deploy and close.** Apply the approved deploys. Deploy gates:
   `verify_status == "passed"`, and backup never auto-deleted. Crash
   recovery uses `task deploy finalize`. `task sync` writes `Done`. Close
   out in Shape 4: one line per release. Offer an optional manual scraper
   pass and an optional Jellyfin scan.

## Auxiliary subtitles (out of scope)

Missing external subtitles never block, and the agent never searches for
subtitles. The standalone `task subtitles` commands (§Tasks) place
user-supplied subtitles. `task subtitles resolve` renames one of a
collision pair after the user approves keeping both. Token order and plan
schema: `references/formats.md` (§Subtitles).

## Stop conditions

- Multiple or zero Notion matches for a torrent.
- qBit torrent is incomplete or errored, or no longer in qBit.
- A duplicate torrent matching a row that already holds a bound job.
- Missing path mapping (`qbit_root` or `qbit_mount` unset in
  config.json, or `content_path` outside `qbit_root`).
- A video under staging with no episode-map entry.
- A target show found in more than one library root.
- Ambiguous episode or special mapping that survived the research ladder.
- Destination conflict or basename collision.
- Replacement target or scope is uncertain.
- Rename fails on the media share.
- Required credential or permission is missing.
- Another host mutated job state within the freshness window.
