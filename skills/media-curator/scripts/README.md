# media-curator

Deterministic worker for media organization, episode NFO generation,
verification, and Notion status synchronization. Agent skills may call
this project, but file and API operations stay deterministic here.

Path names come from `../references/formats.md` (§Path vocabulary).

## Invoke

The CLI is the Python package in this `scripts/` directory. Run the CLI from the
skill's `scripts/` directory: `uv run media-curator <command>` (equivalently
`python -m media_curator <command>`). Never install anything.

```bash
uv run media-curator <command>
python -m media_curator <command>
```

`--help` on any command is the authoritative usage.

## Development setup

```bash
uv sync --extra dev
# or
pip install -e ".[dev]"
```

## Environment

Env files never live inside the skill package. Two files exist on every setup,
with no environment-variable override for per-host facts.

- Per-host config `~/.config/media-curator/config.json` on all platforms.
  Shape: `{"runtime_root": "<path>", "qbit_mount": "<path>"}` — two keys only,
  no comments.
- Shared env `<runtime_root>/.media-curator/.env`. Secrets and endpoints only.

Load order for secrets: real environment > share env. Earlier sources win.
`--runtime-root` overrides the config value at invocation
(`runtime_root_source`: `flag` or `config`).

`init` seeds the share env from `env.sample` minus per-host keys (secret
placeholders) and seeds `config.json` by JSON merge, never overwriting an
existing key. `init --qbit-mount <path>` fills `qbit_mount` when absent.
`context init` writes no qBit line. The qBit-side root arrives per torrent
from the API (`save_path`). Compose
`source_path = qbit_mount + content_path − save_path`.
When the agent asks the user for the runtime data root, recommend the library
root (the media share root) so `.media-curator/` lives under it by default.
`preflight` and `init` recommend that placement. Secrets never flow through
chat. The agent points at the share env file and line. The user hand-edits them.

`preflight` returns the v3 payload: `state`, `message`, `runtime_root`,
`runtime_root_source`, `context`, `top_level_dirs`, `config`, `capabilities`,
`errors`. `config` is `{ok, missing[]}` (null when no runtime root) with
where-to-fill hints per item. `capabilities` holds `ffmpeg` always.
`preflight --live` adds the Notion and qBittorrent pings. All of it is
report-only.

Preflight states: `no_runtime_root`, `runtime_root_missing`, `needs_init`,
`needs_context`, `ready` (`../references/init.md`).

Runtime state is flat: the CLI is the sole writer of
`<runtime_root>/.media-curator/jobs/<job_id>.json` (no per-job folder). Staging
stays a folder: `<runtime_root>/.media-curator/staging/<job_id>/`. Zero job
files is the normal state of a fresh install. The error signal: a row that
carries a bound torrent (a `Torrent Name` line) but has no matching job file.
Report it and stop for the user. A wrong runtime root is an error.

## Context file

| Command | Effect |
|---|---|
| `context init --file <CONTEXT.md> [--library-root <Destination value>=<path>]... [--note <line>]...` | Write `CONTEXT.md` from the template after the one-time interview. It refuses when the file is already filled. `--note` appends dated lines |

```text
# ~/.config/media-curator/config.json
runtime_root          # config.json: this host's mount of the share root
qbit_mount            # config.json: this host's mount of the qBit download root

# share env: <runtime_root>/.media-curator/.env
MC_QBIT_URL           # share env
MC_QBIT_AUTH          # share env: auto | none | cookie | bearer; default auto
MC_QBIT_API_KEY       # share env: bearer mode; requires qBittorrent >= v5.2.0
MC_QBIT_USER          # share env: cookie mode
MC_QBIT_PASSWORD      # share env: cookie mode
MC_QBIT_PROXY_USER    # share env: optional proxy Basic auth
MC_QBIT_PROXY_PASSWORD
MC_NOTION_TOKEN
MC_NOTION_DATA_SOURCE_ID
```

qBittorrent auth layers in this order. The proxy (tinyauth/nginx) may require
Basic auth. qBittorrent itself needs none, a cookie login, or a Bearer API
key. `MC_QBIT_AUTH=auto` picks bearer when `MC_QBIT_API_KEY` exists, otherwise
cookie when `MC_QBIT_USER` and `MC_QBIT_PASSWORD` exist, otherwise none. Cookie
mode POSTs to `/api/v2/auth/login` and reuses the returned `SID` cookie, which
works on qBittorrent < v5.2. An API key requires qBittorrent >= v5.2.0.

The CLI refuses Proxy Basic and qBittorrent Bearer together: one
`Authorization` header cannot carry both schemes. Use cookie login behind the
proxy, a separate API ingress, or a proxy API-key header instead. The CLI
allows Proxy Basic + cookie.

## Notion

REST only, base `https://api.notion.com`, `Notion-Version: 2026-12-01`.
Credentials come from `MC_NOTION_TOKEN` and `MC_NOTION_DATA_SOURCE_ID` in
the real environment or the share env. The CLI makes every call.

| Command | Effect |
|---|---|
| `notion list [--status <狀態>] [--destination <value>] [--limit N]` | Read rows. The select key is `destination`. |
| `notion set-status <page-id> Downloading\|Organizing\|Verifying` | Judgment status only |
| `notion row-create --title <t> --destination <value> [--season N] [--year N] [--tmdb-id N]` | Create one row after user approval (dry-run prints the planned properties). Defaults `狀態` to `Todo` |

Evidence statuses `Downloaded`, `Done`, `Blocked` belong to `task sync` alone.
`Blocked` comes only from qBittorrent evidence (`error`, `missingFiles`, or a
missing torrent on an incomplete job — no longer in qBit). `Done` jobs keep
terminal protection.
The CLI never writes `備注`. The write commands accept `--dry-run`. The
dry-run JSON is the plan artifact and a mutating run follows only after user
approval. `notion list` fetches all pages by default. It reports
`limited: true` only when an explicit `--limit` stops pagination. `limited:
true` is a hard stop for every consumer. The client retries 429 and 5xx
responses 3 times with exponential backoff. `task sync` appends one line per
bound torrent to `Torrent Name`. Existing lines never change. The database has
no `Context` or `Torrent 檔案` property. The CLI reports a torrent with no
matching row and matches it on normalized title + season against candidate
rows. It stops on zero or multiple matches and never creates rows silently.
Duplicate torrent suspicion: a candidate whose normalized title + season
matches a row that already has a bound job with the same title + season never
auto-binds. Run Stage 3 classification with `qbittorrent files` evidence.
Default: ignore and archive the torrent. The user may pick replace. Several
candidate torrents matching one row with no bound job yet never auto-bind:
Stage 3 lists every candidate (hash, name, size, age). The user picks one to
bind and the others archive. Default: ask again, never auto-pick.
On zero matches the agent asks the user for Destination, release year, and
TMDB id before proposing the row. Row creation goes through the approved
`notion row-create` flow: dry-run plan, user approval, then create.

## Commands

```bash
media-curator preflight [--live]
media-curator init --runtime-root <runtime-root> [--qbit-mount <path>] [--library-root <Destination value>=<path>]... [--live]
media-curator context init --file <CONTEXT.md> [--library-root <Destination value>=<path>]... [--note <line>]...
media-curator status [--job <job.json>] [--runtime-root <runtime-root>] [--stage <stage>] [--notion-status <狀態>] [--qbit-state <state>] [--source all|notion|qbittorrent|job]
media-curator status --source job --runtime-root <runtime-root>
media-curator status --notion-status Downloading --qbit-state stoppedUP
media-curator inventory <path>

media-curator qbittorrent list
media-curator qbittorrent list --complete
media-curator qbittorrent export <hash> release.torrent [--archive-dir <dir>] [--dry-run]
media-curator qbittorrent files <hash>

media-curator notion list
media-curator notion list [--status <狀態>] [--destination <value>] [--limit N]
media-curator notion set-status <page-id> Downloading|Organizing|Verifying [--dry-run]
media-curator notion row-create --title <name> --destination <value> [--season N] [--year N] [--tmdb-id N] [--dry-run]

media-curator diff <a_root> <b_root>
media-curator probe <video-file>
media-curator frames <video-file> [--at 25,50,75] [--out <dir>] [--runtime <seconds>]

media-curator task sync [--job <job.json>] [--runtime-root <runtime-root>] [--dry-run]

media-curator task bind --runtime-root <runtime-root> [--staging-root <staging-root>] --library-root <library-root> --qbit-hash <hash> --notion-page <page-id> [--source-path <source-path>] [--qbit-name <torrent-name>] [--tmdb-id <id>] [--job-suffix <slug>] [--job <job.json>] [--dry-run]

media-curator task stage --source-path <source-path> --staging-root <staging-root> --job <job.json> [--dry-run]

media-curator task split <staging_root> --plan <split-plan.json> [--copy] [--dry-run]

media-curator task organize series <staging_root> <organize_output_root> --mapping <episode-map.json> --job <job.json> [--transfer move|copy] [--force-nfo] [--no-nfo] [--dry-run]
media-curator task organize movie <staging_root> <movie_output_root> --folder-name <movie-folder> [--main-video <name>] --job <job.json> [--dry-run]

media-curator task nfo <candidate_root> --mapping <episode-map.json> --job <job.json> [--force] [--dry-run]

media-curator task verify series <candidate_root> --mapping <episode-map.json> --job <job.json>
media-curator task verify movie <movie_output_root> --folder-name <movie-folder> --job <job.json>

media-curator task deploy new --candidate-root <item> --destination-root <library-target> --job <job.json> [--dry-run]
media-curator task deploy replace --candidate-root <item> --target-root <existing-target> --scope season|series [--season <n>] --job <job.json> [--delete] [--dry-run]
media-curator task deploy merge --candidate-root <item> --target-root <existing-target> --season <n> --job <job.json> [--dry-run]
media-curator task deploy finalize --job <job.json> --candidate-root <item> --destination-root <library-target> [--dry-run]
```

`status --source` is a source selector (`all`, `notion`, `qbittorrent`,
`job`), not a filesystem path. `qbittorrent list` returns each torrent's
`content_path` and `save_path`. Compose
`source_path = qbit_mount + content_path − save_path`.
`qbittorrent export --archive-dir <dir>` writes
`<archive-dir>/<hash12>.torrent`. Use
`<runtime_root>/.media-curator/torrents/` as the archive directory. That path is
the only torrent history location.

`task sync` on a multi-torrent row aggregates evidence per page: any error →
`Blocked`, else any in-progress → `Downloading`, all complete → `Downloaded`.
A missing torrent on an incomplete job is evidence lost: `task sync` writes
`Blocked` (reason: torrent no longer in qBit). A `Done` job keeps terminal protection.
Bind one job per torrent with `--job-suffix`. `task sync` appends one line per
bound torrent to `Torrent Name`. Existing lines never change. One torrent
matching several rows is a stop.

`task split` items may be season-scoped: one item per season folder, one bind
per season row (`季度` rows share the show's `TMDB ID`).

A re-run of `task organize` skips a same-size destination (`already_placed`),
re-pairs its subtitles, and fixes a missing NFO. Every video under staging
needs an episode-map entry. An unmapped video stops organize and lists the file.
`task verify movie <movie_output_root> --folder-name <movie-folder>` verifies
the candidate `<movie_output_root>/<movie-folder>` — the root plus the folder
name.

`task deploy merge` adds the files the existing season lacks for a split-season
row. It never deletes or overwrites and keeps no backup.

A mutating task command fails when another host touched the job within 30
minutes (`last_host`, `last_op_ts`).

All workflow commands emit JSON. Every response carries a fixed `errors[]` key
(empty on success, actionable English entries on failure). Exit codes are the
status signal: 0 success, 1 failure or needs-decision, 2 usage.

## Auxiliary standalone commands

Outside the standard pipeline. Use only when the user explicitly asks for
subtitle placement. Missing subtitles never block the standard workflow.

```bash
media-curator task subtitles series <staging_root> <candidate_root> --mapping <episode-map.json> --job <job.json> [--dry-run]
media-curator task subtitles movie <staging_root> <candidate_root> --folder-name <movie-folder> --job <job.json> [--dry-run]
media-curator task subtitles resolve <staging_root> --plan <rename-plan.json> [--dry-run]
```

`unpaired` subtitles are a review list and block the `task subtitles` command
only.

## Episode map

```json
{
  "series": {
    "title": "Show",
    "year": 2026,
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
      "file": "Show - 24-25.mkv",
      "season": 1,
      "episode": 24,
      "episode_end": 25,
      "title": "Final Two",
      "tmdb_episode_id": 999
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

Season `0` is valid for specials. File paths must be safe relative paths.
`episode_end` is optional and must be `>= episode`. Expanded ranges must not
overlap any other episode in the same season (singles count as one-point
ranges). `task nfo` writes `<episodenumberend>` when `episode_end` exists.
`task nfo` resolves `episode.file` under the supplied `candidate_root`.
File basenames must be unique. Every staging video needs a map entry before
organize applies. `task nfo` rewriting any NFO clears the job's `verify_status`
— re-verify before deploy.
`series.year` is show/movie-level. Notion `發佈年份` is the season or movie
release year. Place the agent-side `mapping-notes.json` review artifact beside
the episode map. The CLI never reads it (`../references/formats.md`).

## Verify

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
uv build
```

## Layout

```text
media_curator/   Python package
tests/unit/      Unit and workflow tests
```
