# media-curator

Deterministic worker for media organization, episode NFO generation,
verification, and Notion status synchronization. Agent skills may call
this project, but file and API operations stay deterministic here.

Path names come from `../references/formats.md` (§Path vocabulary). The
reference map is `../references/README.md`.

## Setup

```bash
uv sync --extra dev
```

## Environment

Env files never live inside the skill package. `init` seeds both files
when absent and never overwrites. The per-host home file holds only
`MC_JOB_ROOT=<this host's mount of the share root>`. On Windows it is
`%APPDATA%\media-curator\.env`. Elsewhere it is
`~/.config/media-curator/.env` or
`$XDG_CONFIG_HOME/media-curator/.env`. The shared file
`<job_root>/.media-curator/.env` holds secrets and endpoints only. Load
order: real environment > `MC_ENV_FILE` > CWD `.env` > home file >
share file. Earlier sources win. Fill the secret keys in the shared file.

```text
MC_JOB_ROOT           # home file only: this host's mount of the share root

MC_QBIT_URL           # share file
MC_QBIT_AUTH          # share file: auto | none | cookie | bearer; default auto
MC_QBIT_API_KEY       # share file: bearer mode; requires qBittorrent >= v5.2.0
MC_QBIT_USER          # share file: cookie mode
MC_QBIT_PASSWORD      # share file: cookie mode
MC_QBIT_PROXY_USER    # share file: optional proxy Basic auth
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
the shared env file. The CLI makes every call.

| Command | Effect |
|---|---|
| `notion list [--status <狀態>] [--destination <value>]` | Read rows. The select key is `destination`. |
| `notion set-status <page-id> downloading\|organizing\|verifying` | Judgment status only |
| `notion set-context <page-id> --file <context-file>` | Replace the whole `Context` property with the agreed block |
| `notion attach-torrent <page-id> <torrent-file>` | Upload one `.torrent` (max 20 MB) into `Torrent 檔案` |
| `notion row-create --title <t> --destination <value> [--season N] [--year N] [--tmdb-id N]` | Create one row after user approval (dry-run prints the planned properties) |

Evidence statuses `downloaded`, `done`, `blocked` belong to `task sync` alone.
The CLI never writes `備注`. The three write commands accept `--dry-run`. The
dry-run JSON is the plan artifact and a mutating run follows only after user
approval. The CLI reports a torrent with no matching row and matches it on
normalized title + season against candidate rows. It stops on zero or
multiple matches and never creates rows silently. Row creation goes through
the approved `notion row-create` flow (decision #10): dry-run plan, user
approval, then create.

## Commands

```bash
uv run media-curator preflight
uv run media-curator init --job-root <job-root> [--library-root <Destination value>=<path>]... [--live]
uv run media-curator status
uv run media-curator status --source job --job-root <job-root>
uv run media-curator inventory <path>

uv run media-curator qbittorrent list
uv run media-curator qbittorrent list --complete
uv run media-curator qbittorrent export <hash> release.torrent
uv run media-curator qbittorrent files <hash>

uv run media-curator notion list
uv run media-curator notion list --status todo --destination <value>
uv run media-curator notion set-status <page-id> downloading|organizing|verifying --dry-run
uv run media-curator notion set-context <page-id> --file <context-file> --dry-run
uv run media-curator notion attach-torrent <page-id> <torrent-file> --dry-run
uv run media-curator notion row-create --title <name> --destination <value> [--season N] [--year N] [--tmdb-id N] --dry-run

uv run media-curator diff <a_root> <b_root>
uv run media-curator probe <video-file>
uv run media-curator frames <video-file> [--at 25,50,75] [--out <dir>]

uv run media-curator task sync --job <job.json> --dry-run

uv run media-curator task bind --job-root <job-root> --staging-root <staging-root> --library-root <library-root> --qbit-hash <hash> --notion-page <page-id> [--source-path <source-path>] [--qbit-name <torrent-name>] [--tmdb-id <id>] [--job-suffix <slug>] [--job <job.json>]

uv run media-curator task stage --source-path <source-path> --staging-root <staging-root> --job <job.json> --dry-run

uv run media-curator task split <staging_root> --plan <split-plan.json> [--copy] --dry-run

uv run media-curator task organize series <staging_root> <organize_output_root> --mapping <episode-map.json> --job <job.json> [--transfer move|copy] [--no-nfo]
uv run media-curator task organize movie <staging_root> <movie_library_parent> --folder-name <movie-folder> --job <job.json> --dry-run

uv run media-curator task nfo <candidate_root> --mapping <episode-map.json> --job <job.json> --force

uv run media-curator task verify series <candidate_root> --mapping <episode-map.json> --job <job.json>
uv run media-curator task verify movie <candidate_root> --folder-name <movie-folder> --job <job.json>

uv run media-curator task deploy new --candidate-root <item> --destination-root <library-target> --job <job.json> --dry-run
uv run media-curator task deploy replace --candidate-root <item> --target-root <existing-target> --scope season|series --season <n> --job <job.json> [--delete]
uv run media-curator task deploy finalize --job <job.json> --candidate-root <item> --destination-root <library-target> --dry-run
```

`status --source` is a source selector (`all`, `notion`, `qbittorrent`,
`job`), not a filesystem path.

All workflow commands emit JSON. Errors return a non-zero exit status.

## Auxiliary standalone commands

Outside the standard pipeline. Use only when the user explicitly asks for
subtitle placement. Missing subtitles never block the standard workflow.

```bash
uv run media-curator task subtitles series <staging_root> <candidate_root> --mapping <episode-map.json> --job <job.json>
uv run media-curator task subtitles movie <staging_root> <candidate_root> --folder-name <movie-folder> --job <job.json>
uv run media-curator task subtitles resolve <staging_root> --plan <rename-plan.json> --dry-run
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
`series.year` is show/movie-level. Notion `發佈年份` is the season or movie
release year.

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
