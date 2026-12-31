# Formats contract

The single owner for every data shape the CLI and agents exchange: path
vocabulary, job file, episode map, and media layout. Behavioral rules (statuses,
services, deploy) live in `workflow.md`.

**Contents**

- Path vocabulary
- Job file
- Episode map
- Mapping notes
- Media layout

## Path vocabulary

| Term | Meaning |
|---|---|
| `runtime_root` | The media root that holds `.media-curator/jobs/`. The job file is `<runtime_root>/.media-curator/jobs/<job_id>.json` (flat, no per-job folder). |
| `staging_root` | Media-side staging root. Per-release subpaths live under it, for example `<staging_root>/<release>/`. Bind omits → derived default `<runtime_root>/.media-curator/staging/<job_id>/`. |
| `destination path` | Destination library folder for a release: `<runtime_root>/<Destination value>`. `<Destination value>` is the Notion `Destination` value, a folder name under `runtime_root`. When the folder does not exist, stop and report. |
| `source_path` | Release path the CLI can open on the current agent host, local or SMB mount. `task bind --source-path` records it and `task stage --source-path` uses it. |
| `qbit_root` | The qBit-side download root (for example `/downloads`): qBit's own view, not a host path. Lives in `~/.config/media-curator/config.json`, seeded by `init --qbit-root` and never overwritten. |
| `qbit_mount` | This host's mount of `qbit_root` (for example `//192.168.5.6/qbittorrent`), from `~/.config/media-curator/config.json`, seeded by `init --qbit-mount` and never overwritten. `context init` writes no qBit line. Compose `source_path = qbit_mount + (content_path − qbit_root)`. The qBit-side path never enters job state. |
| `organize_output_root` | Series candidate area. The CLI creates the series directory under it. Recommended default: `<runtime_root>/.media-curator/organized/<job_id>/`. |
| `movie_output_root` | Movie candidate area. Organize writes `<movie_output_root>/<movie folder>` under it. Recommended default: `<runtime_root>/.media-curator/organized/<job_id>/`. |
| `candidate_root` | Actual item directory after organize: `<organize_output_root>/<series dir>` for series, or `<movie_output_root>/<movie folder>` for movies. Deploy consumes this path. |
| `destination_root` | New library path for `task deploy new`. It must not exist yet. |
| `target_root` | Existing library path for `task deploy replace` and `task deploy merge`. |

Composition:

```text
runtime_root           <media root>
job.json           <runtime_root>/.media-curator/jobs/<job_id>.json

staging_root       <runtime_root>/.media-curator/staging/<job_id>/  # derived default
archive            <runtime_root>/.media-curator/torrents/<hash12>.torrent
source_path        <qbit_mount> + (content_path − qbit_root)  # opened by the CLI on this host

series candidate   <organize_output_root>/<series dir>
movie candidate    <movie_output_root>/<movie folder>
deploy new         candidate_root -> destination_root
deploy replace     candidate_root -> target_root
deploy merge       candidate_root/<Season NN> -> target_root/<Season NN>  # missing files only
```

Per-host facts (`runtime_root`, `qbit_root`, `qbit_mount`) live in
`~/.config/media-curator/config.json`:

```json
{"runtime_root": "<this host's mount of the share root>", "qbit_root": "<qBit-side download root>", "qbit_mount": "<this host's mount of that root>"}
```

Three keys only, no comments. Secrets live in the real environment or
the share env `<runtime_root>/.media-curator/.env`. Load order: real
environment > share env. `--runtime-root` overrides the config value at
invocation (`runtime_root_source`: `flag` or `config`). No environment
variable overrides `config.json`.

### Context file

`<runtime_root>/.media-curator/CONTEXT.md` is a plain memory file. The
packaged template carries a template marker. Remove the marker to mark the
file filled. Two sections:

- `## Ignored`: torrent or show names the user marked once. Never ask again.
  Covers long-standing private-tracker membership torrents.
- `## Notes`: dated lines for corrections, quirks, and preferences.

`context init` writes the skeleton. `--note <line>` appends one dated line.

A wrong `runtime_root` is an error, not an empty success: the job must resolve at
`<runtime_root>/.media-curator/jobs/<job_id>.json`. Discovery never lies: a
missing `jobs/` directory or zero jobs while Notion rows exist is an error,
never an empty success.

For movies, `task organize movie <staging_root> <movie_output_root>
--folder-name <movie folder>` builds `<movie_output_root>/<movie folder>`.
The resulting `candidate_root` is that folder, outside the library.
`task verify movie <movie_output_root> --folder-name <movie folder>` runs on
the candidate `<movie_output_root>/<movie folder>`. `task deploy new --candidate-root <folder>` promotes it into
the library. Movies and series share this one model: candidate outside the
library, deploy promotes it.

`task deploy merge` takes `--candidate-root <item>`, `--target-root <show>`,
and `--season <n>`. It moves files the existing library season lacks from the
candidate season folder. Same-size duplicates skip and different sizes stop.
The dry-run reports `{move, skip_same_size, collision}`, collision paths, and
`no backup; nothing deleted or overwritten`.

### Not filesystem paths

- `status --source` selects which sources to query: `all`, `notion`,
  `qbittorrent`, or `job`. It is a source selector, not a path.
- `--scope` selects replacement scope: `season` or `series`.
- `--transfer` selects the organize transfer: `move` (default) or `copy`.
- `--season` is a season number, not a path.

`qbittorrent list` returns each torrent's `content_path` and `save_path`. Those
values are qBit's own view of the release. They are live qBit evidence: not job
fields, not config paths, and never persisted. `save_path` stays in the payload
as evidence only. The agent composes this host's `source_path` before any file
operation:

```text
composition:       qbit_mount + (content_path − qbit_root)
content_path:      /downloads/bd/[Group] Show
qbit_root:         /downloads
qbit_mount:        //192.168.5.6/qbittorrent
CLI/SMB view:      //192.168.5.6/qbittorrent/bd/[Group] Show
--source-path      //192.168.5.6/qbittorrent/bd/[Group] Show
```

Strip the `qbit_root` prefix from `content_path`, then prepend `qbit_mount`.
Why not `save_path`: `save_path` is per-category (`/downloads/bd`), so stripping
it drops the subfolder and yields a wrong host path. A torrent whose
`content_path` does not start with `qbit_root` sits outside the mapped root
— stop and report (it belongs to a category on another path). `qbit_root` and
`qbit_mount` live in `config.json`. `init --qbit-root` and `init --qbit-mount`
seed them. The two views may be the same string when both hosts share one path,
but neither implies the other. Only `source_path` reaches file operations.

### Notion list output

`notion list` returns `{rows, limited}`. It fetches all pages by default.
`limited: true` appears only when an explicit `--limit` stops pagination.
`limited: true` is a hard stop for every consumer — never treat the row list as
complete.

### Notion row fields

Row fields: `Name` (title), `Status` (select), `Season` (number), `Release Year`
(number), `Notes` (rich text), `Destination` (select), `TMDB ID` (number), and
`Torrent Name` (text). The database has no `Context` or `Torrent 檔案` property.
`Torrent Name` is append-only. `task sync` appends one line per bound torrent
from the job's `qbit_name`. Existing lines are never rewritten. Split-season
torrents from different release groups all have one line each.

## Job file

The CLI is the sole writer of `job.json`. `task bind` creates or rebinds it, task
commands read it, and successful task commands advance the recorded stage. Agents
never hand-edit the file.

The job file is a local execution join record, not a Notion status tracker.
`Status` in Notion stays the source of truth for status. The job file only records
what the CLI executed on this host.

Location (flat, no per-job folder):

```text
<runtime_root>/.media-curator/jobs/<job_id>.json   # CLI-written
<runtime_root>/.media-curator/staging/<job_id>/    # derived default staging folder
```

The CLI writes only `job.json`. It does not create `plan.json`, `events.jsonl`,
or `reports/`. Agent-written artifacts — `episode-map.json`, `inventory.json`,
`mapping-notes.json` — live wherever the agent places them. Pass them
explicitly (`--mapping`). The CLI never reads extra review notes.

Required keys:

```json
{
  "job_id": "uuid",
  "stage": "download",
  "runtime_root": "/path/media",
  "staging_root": "/path/staging",
  "library_root": "/path/library",
  "notion_page_id": "uuid",
  "qbit_hash": "hash"
}
```

Optional keys:

```text
qbit_name
source_path
tmdb_id
media_type
folder_name
episode_map_path
organize_output_root
movie_output_root
candidate_root
destination_root
target_root
verify_status
nfo_status
subtitle_status        # auxiliary only; written by `task subtitles`
blockers
history                # CLI task ledger: entries {task, detail, outcome, ts}, cap 50
last_host              # host that executed the last mutation
last_op_ts             # UTC ISO timestamp of the last mutation
```

The CLI rejects unknown keys. The CLI reads deprecated aliases for older job
files only. Current CLI versions never write them.

`source_path` is the release path the CLI can open on this host, directly or
through an SMB mount. `task bind --source-path` records it and `task stage
--source-path` consumes it. The path qBittorrent reports on its own host is
live qBit evidence only. The CLI never persists it in job state.

Bind:

```bash
media-curator task bind \
  --runtime-root <runtime-root> \
  [--staging-root <staging-root>] \
  --qbit-hash <hash> \
  --notion-page <page-id> \
  [--source-path <source-path>] \
  [--qbit-name <torrent-name>] \
  [--tmdb-id <id>] \
  [--job-suffix <slug>] \
  [--job <job.json>]
```

`--staging-root` is optional. When omitted, it derives
`<runtime_root>/.media-curator/staging/<job_id>/`.

The job id is `qbit_hash[:12]`, plus `-<slug>` when `--job-suffix` exists
(lowercase ascii, hyphen-separated, total ≤16 chars). Multi-item releases
(M16/M17) bind one job per item with a distinct suffix.

Multi-torrent row: one row may carry several torrents (split season). Bind one
job per torrent with a distinct `--job-suffix`. `task sync` aggregates evidence
per page: any error → `Blocked`, else any in-progress → `Downloading`, all
complete → `Downloaded`. `task sync` appends one line per bound torrent to
`Torrent Name`. One torrent matching several rows is a stop condition.
A missing torrent on an incomplete job is evidence lost: `task sync` writes
`Blocked` (reason: no longer in qBit). A `Done` job keeps terminal protection.
Duplicate torrent suspicion: a candidate whose normalized title + season matches
a row that already has a bound job with the same title + season never auto-binds.
Run Stage 3 classification with `qbittorrent files` evidence. Default: ignore
and archive the torrent. The user may pick replace.

Torrent archive: `qbittorrent export --archive-dir <dir>` writes
`<archive-dir>/<hash12>.torrent`. Use
`<runtime_root>/.media-curator/torrents/` as the archive directory. That path is
the only torrent history location. The database has no `Torrent 檔案` or
`Context` property.

Job history: `history` is a CLI ledger of `{task, detail, outcome, ts}` entries,
capped at 50. A re-open of a `Done` row by a new hash appends one entry to the
NEW job's history: task `row_reopened`, outcome `ok`, detail
`[YYYY-MM-DD] re-open: Done row received new hash <hash12> (<name>)`. The name
comes from `qbit_name`, else the torrent name. A re-open without a usable job
file skips the history record. No Notion `Context` carries this record.

The CLI refuses rebinding to a different `notion_page_id` or `qbit_hash`.
Fixing a bad bind means removing or renaming the job file, a visible action.

Stages:

```text
download < stage < organize < verify < done
```

The ladder is monotonic. The CLI refuses regressions.

- `task stage` records `stage`.
- `task organize` records `organize`.
- `task verify` records `verify` and `verify_status`.
- `task nfo` updates `nfo_status` but does not advance the stage.
- `task subtitles` updates `subtitle_status` but does not advance the stage. It is
  an auxiliary standalone command, never a required pipeline step.
- `task deploy` requires `verify_status == "passed"` and records `done`.

`replace` is a deploy scope, not a job stage.

## Episode map

Classification comparisons (merge versus replace) run on mapped episode numbers
from this map, not on raw filename numbers. Release numbering schemes diverge
(`analysis.md` §1.1 and §1.3).

```json
{
  "series": {
    "title": "Show",
    "year": 2026,
    "original_language": "ja",
    "tmdb_id": 123,
    "tvdb_id": 456,
    "anilist_id": 789
  },
  "episodes": [
    {
      "file": "Show - 01.mkv",
      "season": 1,
      "episode": 1,
      "title": "Episode One",
      "tmdb_episode_id": 321
    },
    {
      "file": "Show - SP01.mkv",
      "season": 0,
      "episode": 2,
      "title": "Special Two",
      "tmdb_episode_id": 654
    }
  ]
}
```

Validation:

- `series.title`: required non-empty string.
- `series.original_language`: optional ISO 639-1 two-letter lowercase code
  (agent-filled from TMDB). Drives the dual-language subtitle rule.
- `episodes`: non-empty array.
- `file`: safe relative path from the root passed to `inventory`, `nfo`,
  `organize`, and `verify`.
- Reject absolute paths, `..`, backslashes, and NUL bytes.
- `season`, `episode`: non-negative integers.
- `episode_end`: optional non-negative integer. When present it must be
  `>= episode`. Expanded ranges must not overlap any other episode range in
  the same season (a single episode counts as a one-point range).
- `season: 0`: specials.
- `title`: required non-empty string.
- File paths: unique.
- File basenames: unique.
- `(season, episode)`: unique.
- Provider IDs: optional positive integers.
- `series.tmdb_id`: TMDB show id for TV or movie id for movies. Never a season id.
- `tmdb_episode_id`: episode id only. Not a substitute for `series.tmdb_id`.
- `series.year`: show-level year for TV or movie year for movies. Notion
  `Release Year` is the season or movie release year. Do not copy it here.

## Mapping notes

Agent-side sidecar `mapping-notes.json` placed beside `episode-map.json`. The
CLI never reads it. It is the review artifact: per-item evidence and the user
approval flags. Stop until the user approves every flagged item.

```json
{
  "items": [
    {
      "file": "Show - SP01.mkv",
      "source_url": "https://example.com/wiki",
      "title": "Special One",
      "release_date": "2025-01-01",
      "sequence": 1,
      "confidence": 0.4
    }
  ],
  "approvals": {
    "season_00": ["Show - SP01.mkv"],
    "absolute_conversion": [],
    "scheme_choice": [],
    "merged_episodes": ["Show - 24-25.mkv"],
    "cross_show": [],
    "competing_versions": [],
    "low_confidence": ["Show - SP01.mkv"]
  }
}
```

- `items[]`: per-item evidence — source URL, title, release date, sequence,
  and confidence.
- `approvals`: user approval flags: `season_00` (Season 00),
  `absolute_conversion` (absolute conversions), `scheme_choice` (single-season
  collapse or ruler choice), `merged_episodes` (merged episodes), `cross_show`
  (cross-show material), `competing_versions` (competing versions), and
  `low_confidence` (low-confidence mappings). List the approved file paths per
  flag. An empty list means no approval requested for that category.

## Media layout

Series:

```text
Series folder/
└─ Season NN/
   ├─ <original video filename>
   └─ <original video basename>.nfo
```

- Preserve video filenames.
- Use zero-padded `Season NN`.
- Use `Season 00` for specials.
- Episode NFO basename must match the video basename.
- Every video under staging needs an episode-map entry before organize applies.
  An unmapped video stops organize (fail-closed) and lists the file. The agent
  flags it for the user.
- Organize re-run: an existing destination with the same size skips and reports
  under `already_placed`. The re-run re-pairs its subtitles and fixes a
  missing NFO. A different-size destination conflict stops.

Movies:

- Preserve the user's movie folder name.
- Preserve the movie filename.
- Do not generate `movie.nfo`.

Subtitles have two sources and one rule: subs present at organize time end
up beside their video. The CLI flags media with no subs at all and never
blocks it.

- **Torrent-native subs**: `task organize` moves them beside the matched video
  with the video basename and a normalized locale tag (default on. No opt-out
  flag. `<staging>/subs/` is never touched by organize).
- **User-supplied subs**: the standalone `task subtitles series|movie`
  commands pair files from `<staging>/subs/` — auxiliary, never a required
  pipeline step, and missing subs never block `Done`.
- **Embedded soft subs**: muxed subtitle tracks count as "has subtitles" —
  detect with ffprobe (`probe`) before flagging a file as sub-less. When no
  probe is available, infer from filename tags (`SRTx2`, `ASSx2`,
  `内嵌`, `内封`, `簡日`, `Sub(...)`, `CHS&CHT`). `外挂`/`外掛` means external
  sidecars, not embedded. The organize report labels each file as
  `verified`, `absent`, `inferred`, or `uninferable`. `verified` means probe
  confirms embedded tracks. `absent` means probe confirms zero embedded tracks
  and no sidecar — the strongest sub-less flag. `inferred` means the tag says
  embedded with medium confidence and no verification. `uninferable` means no
  evidence either way. Report data only — never blocks.
- **Locale normalization**: canonical tags are lowercase and match
  Jellyfin's culture table exactly (`zh-hant`, `zh-tw`, `zh-hk`, `zh-cn`).
  Two tiers: explicit regional tokens (`zh-tw`, `zh-hk`, `zh-cn`) pass through
  as-is. Generic tokens (`cht`, `tc`, `chs`, `sc`, `big5`) promote to the
  script-general form (`zh-hant`, `zh-hans`). Never collapse an explicit region
  to the general tag.
- **Dual-language subs**: when a sub's tokens carry multiple languages,
  drop the media's `series.original_language` and keep the non-native one.
  Same-family variants collapse to the script-general tag. The CLI keeps and
  reports subs that carry ONLY the native language (`native_only_possible_sdh`).
  It never drops them and never adds an `sdh` flag automatically (no-guess).
- **Collisions**: two source subs normalizing to one target name are
  NOT auto-suffixed. Organize places the first, skips the rest, and reports
  `subtitle_collisions`. The agent derives a content signature, asks the user
  (keep all?), then applies `task subtitles resolve` with a rename plan — the
  CLI enforces the plan and renames. The agent never edits files directly. Safe
  Jellyfin token order: `<video>.<signature>.<lang>[.<flags>].<ext>` — the
  language sits rightmost so a language-named signature cannot hijack the
  language slot (Jellyfin parses tokens from the end. Last language wins).
- **Vobsub pairs**: `.idx`+`.sub` with the same stem move as one unit.
  The report lists a lone half in `unpaired` and never drops it.
- Flag sub-less media in the report. Do not search for external subtitles.
- Preserve language and flags. Normalize known language tags. Report unknown
  tags.

Rename plan for `task subtitles resolve`:

```json
{"renames": [{"file": "Subs/Show - 01.ass", "to": "Show - 01.Commentary V2.en.ass"}]}
```

Validation: `file` is a safe relative path under the staging root. `to` is a
bare filename (no separators, no `.`/`..`, non-empty). Targets must not
casefold-collide with existing siblings or other targets. Any violation
renames nothing.

Split plan for `task split` (M16/M17 — one torrent, several items):

```json
{"items": [{"name": "Item Folder", "files": ["MovieA/MovieA.mkv", "MovieA/MovieA.srt"]}]}
```

Validation: every planned file exists under the staging root and the plan
assigns it exactly once. Item names pass the folder-name rules. Each item has
at least one video. Destinations live under `<staging>/_items/<name>/`.
Unplanned files stay untouched. Two-phase: full validation, then moves. Any
violation moves nothing. The CLI skips a same-size existing destination. A
different-size destination aborts the split.

Split items may be season-scoped: one item per season folder, one bind per
season row (`Season` rows share the show's `TMDB ID`). Walk: `inventory` → seasons
detected → split plan (season items) → bind each item to its row. Cross-ref
`analysis.md` §1.4 (non-standard structures) and §2.6 (M10/M11 multi-season
collection).

Extras:

- Keep artwork in the movie or series folder.
- Move all other non-main files to `EXTRA/`.
- Do not claim Jellyfin indexes `EXTRA/`.

NFO minimum:

```xml
<episodedetails>
  <title>Episode Title</title>
  <season>0</season>
  <episode>2</episode>
</episodedetails>
```

When the mapping carries `episode_end`, the generated NFO gains
`<episodenumberend>` immediately after `<episode>`. Maps without it stay
byte-identical.
