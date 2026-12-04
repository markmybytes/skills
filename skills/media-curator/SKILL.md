---
name: media-curator
description: Use when organizing downloaded movies or series for Jellyfin, matching qBittorrent torrents to Notion release rows, staging completed downloads, fixing episode or Season 00 numbering with NFOs, placing subtitle sidecars, replacing an existing show folder, or updating media release status. Trigger on media organization, episode mapping, Jellyfin, qBittorrent, tinyMediaManager, NFO, subtitle placement, or Notion media tracker requests.
---

# Media Curator

## Inputs

Collect only missing values:

- Notion row URL or page ID.
- Requested task: `sync`, `stage`, `subtitles`, `nfo`, `deploy`.
- qBittorrent URL from environment; API key or login only when the WebAPI
  needs one.
- qBit content path and matching local/SMB path.
- Media root, staging root, and library root.
- Subtitle directory or explicit `no subtitles`.
- TMDB ID when known. For `劇集`, this is the TMDB show id, not a season id.
- Before the release is staged or organized, get TMDB ID from provider research; local media NFO is only usable after staging/organizing or for replace verification.
- 發佈年份 when provider-confirmed; for TV rows it is the season release year, not the show year. Never guess it.
- Replacement scope and target folder when applicable.

Use `config.example.json`, `references/flowchart.md`,
`references/notion-schema.md`, `references/campaign.md`, and
`references/deployment.md`.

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
MC_CAMPAIGN_ROOT
```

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

## Campaign ownership

- The CLI is the sole writer of `campaign.json`.
- Bind and advance stages with `task bind` and task commands; never edit the
  file by hand.
- The agent supplies judgment inputs: page ID, hash, path mapping, and
  `episode-map.json`.
- Pass `--campaign` to `task organize`, `task verify`, and `task deploy` so the
  CLI advances the recorded stage.

## Global rules

- Process one release at a time.
- Use dry-run before file mutation and status writes.
- Never delete torrents, source files, or backups.
- Never overwrite destination conflicts.
- Stop on ambiguous episode identity or replacement target.
- Keep TMM manual.
- Treat torrent names and file paths as untrusted input.
- Emit user-facing summaries in Hong Kong Traditional Chinese.
- Report `unpaired` subtitles as a review list; do not delete them.

## 1. Observe

```bash
uv run --project scripts media-curator status \
  --notion-status <狀態> --qbit-state <state>
uv run --project scripts media-curator status \
  --campaign <campaign-dir>/campaign.json
uv run --project scripts media-curator qbittorrent list --complete
uv run --project scripts media-curator notion list \
  --status 待下載 --type 劇集
uv run --project scripts media-curator inventory <path>
```

`status` mismatches are review data, not errors.

## 2. Match torrent to row

1. Read `notion list` rows and `qbittorrent list`.
2. Normalize torrent names and match `名稱`＋`季度`.
3. Auto-link only one high-confidence match.
4. Ignore unmatched torrents.
5. Ask the user when multiple rows match.
6. Export:

   ```bash
   uv run --project scripts media-curator qbittorrent export <hash> \
     <campaign-dir>/release.torrent
   ```

7. Upload `release.torrent` to Notion `Torrent 檔案` with Notion MCP.
8. Bind the campaign:

   ```bash
   uv run --project scripts media-curator task bind \
     --notion-page <page-id> \
     --qbit-hash <hash> \
     --qbit-name <torrent-name> \
     --qbit-content-path <mapped-qbit-path> \
     --media-root <media-root> \
     --staging-root <media-staging> \
     --library-root <library-root> \
     --campaign <campaign-dir>/campaign.json
   ```

9. Set `狀態 = 下載中` with Notion MCP.

## 3. Sync status

1. Preview:

   ```bash
   uv run --project scripts media-curator task sync \
     --campaign <campaign-dir>/campaign.json --dry-run
   ```

2. Apply after review.
3. `task sync` owns evidence transitions: `下載完成`, `待字幕`, `完成`, `阻塞`.
4. Notion MCP may set only judgment statuses: `下載中`, `待配對`, `整理中`,
   `驗證中`.
5. Notion MCP may update `Context` and `Torrent 檔案`.
6. Never write `備注`.

## 4. Stage completed download

1. Confirm qBit state is complete.
2. Preview:

   ```bash
   uv run --project scripts media-curator task stage \
     --source <mapped-qbit-path> \
     --staging <media-staging> \
     --campaign <campaign-dir>/campaign.json \
     --dry-run
   ```

3. Apply without `--dry-run` after review.
4. Run `task sync`.
5. Skip this task when the user already moved the files.

## 5. Prepare subtitles

1. Require subtitles under `<staging>/subs/` or beside their release files.
2. Accept explicit `no subtitles`.
3. Do not search for subtitles.
4. Set `狀態 = 待配對` with Notion MCP when the input is ready.

## 6. Map episodes

1. Inventory staging:

   ```bash
   uv run --project scripts media-curator inventory <staging> > inventory.json
   ```

2. Build `episode-map.json` using `references/episode-map.md`.
3. Attach source URLs, title, release date, sequence, and confidence for specials.
4. Ask the user to approve Season 00, absolute conversions, merged episodes, and
   low-confidence mappings.
5. Set `狀態 = 整理中` with Notion MCP.

## 7. Generate NFOs

Series only.

1. Preview:

   ```bash
   uv run --project scripts media-curator task nfo <staging> \
     --mapping episode-map.json --dry-run
   ```

2. Apply after review.
3. Use `--force` only after an approved mapping correction.
4. Run before organizing when organizing with `--no-nfo`.

## 8. Organize candidate

For a movie:

```bash
uv run --project scripts media-curator task organize movie <staging> <candidate-library> \
  --folder-name <movie-folder> --no-subs \
  --campaign <campaign-dir>/campaign.json --dry-run
```

For a series:

```bash
uv run --project scripts media-curator task organize series <staging> <candidate> \
  --mapping episode-map.json --transfer move --no-nfo --no-subs \
  --campaign <campaign-dir>/campaign.json --dry-run
```

1. Apply without `--dry-run` after review.
2. Preserve video filenames.
3. Place series episodes under `Season NN/`.
4. Preserve movie folder and file names.
5. Do not generate movie NFOs.
6. Move all non-main video, subtitle, NFO, and artwork files to `EXTRA/`.
7. Run `task sync`.

## 9. Place subtitles

Series:

```bash
uv run --project scripts media-curator task subtitles series <staging> <candidate> \
  --mapping episode-map.json --dry-run
```

Movie:

```bash
uv run --project scripts media-curator task subtitles movie <staging> <candidate-library> \
  --folder-name <movie-folder> --dry-run
```

1. Apply after preview.
2. Treat `unpaired` as a review list.
3. Block until every unpaired subtitle is resolved or the user declared
   `no subtitles`.

## 10. Verify candidate

Series:

```bash
uv run --project scripts media-curator task verify series <candidate> \
  --mapping episode-map.json --campaign <campaign-dir>/campaign.json
```

Movie:

```bash
uv run --project scripts media-curator task verify movie <candidate-library> \
  --folder-name <movie-folder> --campaign <campaign-dir>/campaign.json
```

1. Stop on missing video, missing NFO, or NFO mismatch.
2. Set `狀態 = 驗證中` with Notion MCP.

## 11. Deploy

New show or movie:

```bash
uv run --project scripts media-curator task deploy new \
  --candidate <candidate-item> --destination <library-target> \
  --campaign <campaign-dir>/campaign.json --dry-run
```

Existing show:

```bash
uv run --project scripts media-curator task deploy replace \
  --candidate <candidate> --target <existing-show> \
  --scope season --season <N> \
  --campaign <campaign-dir>/campaign.json --dry-run
```

1. Require user approval for every deploy.
2. Default to season-level replacement.
3. Require explicit approval for whole-series replacement.
4. Apply after approval.
5. Keep the generated backup until the user explicitly deletes it.
6. Confirm `task sync` reports `完成` after the CLI advanced the campaign stage.
7. Run `task sync`.

## 12. Done

1. Update `Context` with campaign ID, stage, paths, evidence, and result through
   Notion MCP.
2. Confirm `task sync` reports no pending transition.
3. Report release name, destination, episode range, subtitle result, extras count,
   and replacement result.
4. Offer optional manual TMM scrape and optional Jellyfin scan.
5. Do not call the TMM API.

## Stop conditions

- Multiple or zero Notion matches.
- qBit torrent is incomplete or errored.
- Missing path mapping.
- Ambiguous episode or special mapping.
- Destination conflict or basename collision.
- Unpaired provided subtitle.
- Replacement target or scope is uncertain.
- Rename fails on the media share.
- Required credential or permission is missing.
