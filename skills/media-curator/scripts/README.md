# media-curator

Deterministic worker for media organization, episode NFO generation, subtitle
renaming, verification, and Notion status synchronization. Agent skills may call
this project, but file and API operations stay deterministic here.

## Setup

```bash
uv sync --extra dev
```

## Environment

Copy `.env.sample` to `.env` in this directory and fill in the secrets. The CLI
auto-loads `.env` from the current working directory at startup; variables
already set in the real environment take precedence.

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
MC_CAMPAIGN_ROOT
```

qBittorrent auth is layered: the proxy (tinyauth/nginx) may require Basic auth
while qBittorrent itself needs none, a cookie login, or a Bearer API key.
`MC_QBIT_AUTH=auto` picks bearer when `MC_QBIT_API_KEY` is set, otherwise cookie
when `MC_QBIT_USER` and `MC_QBIT_PASSWORD` are set, otherwise none. Cookie mode
POSTs to `/api/v2/auth/login` and reuses the returned `SID` cookie, which works
on qBittorrent < v5.2; an API key requires qBittorrent >= v5.2.0.

Proxy Basic and qBittorrent Bearer are refused together: one `Authorization`
header cannot carry both schemes. Use cookie login behind the proxy, a separate
API ingress, or a proxy API-key header instead. Proxy Basic + cookie is allowed.

## Commands

```bash
uv run media-curator status
uv run media-curator inventory <path>

uv run media-curator qbittorrent list
uv run media-curator qbittorrent list --complete
uv run media-curator qbittorrent export <hash> release.torrent

uv run media-curator notion list
uv run media-curator notion list --status 待下載 --type 劇集

uv run media-curator task sync --campaign <campaign.json> --dry-run

uv run media-curator task bind --notion-page <page-id> --qbit-hash <hash> --media-root <media-root> --staging-root <media-staging> --library-root <library-root>

uv run media-curator task stage --source <qbit-path> --staging <media-staging>

uv run media-curator task organize series <staging> <candidate> --mapping episode-map.json --dry-run
uv run media-curator task organize series <staging> <candidate> --mapping episode-map.json --no-nfo --no-subs --campaign <campaign.json> --dry-run
uv run media-curator task organize movie <staging> <candidate-library> --folder-name <movie-folder> --no-subs --campaign <campaign.json> --dry-run

uv run media-curator task subtitles series <staging> <candidate> --mapping episode-map.json --dry-run
uv run media-curator task subtitles movie <staging> <candidate-library> --folder-name <movie-folder> --dry-run

uv run media-curator task nfo <staging> --mapping episode-map.json --dry-run

uv run media-curator task verify series <candidate> --mapping episode-map.json --campaign <campaign.json>
uv run media-curator task verify movie <candidate-library> --folder-name <movie-folder> --campaign <campaign.json>

uv run media-curator task deploy new --candidate <candidate-item> --destination <library-target> --campaign <campaign.json>
uv run media-curator task deploy replace --candidate <candidate> --target <existing-show> --scope season --season 1 --campaign <campaign.json>
```

All workflow commands emit JSON. Errors return a non-zero exit status.
`unpaired` subtitles are a review list and block the command.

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
`task nfo` resolves `episode.file` under the supplied staging root.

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
