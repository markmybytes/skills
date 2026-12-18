# media-curator skill/worker — handoff

Use this file to continue the `skills/media-curator` work in a new agent session.
State is as of **2026-12-18**. Keep this document updated after any contract change.

## 1. Mission

Build an agent-friendly skill plus a deterministic CLI worker that organizes
qBittorrent releases into Jellyfin, with Notion as the human-intent/status plane.

Core rule:

- Agent produces judgement and plans.
- CLI performs deterministic file/API mutations and is the sole writer of the local job file.
- User approves high-risk/replacement actions.
- tinyMediaManager (TMM) is manual and optional, never automated.

## 2. Current status

- Branch: `feat/media-organizer`
- Latest commit: `fc96d39 feat(media-curator): Notion REST commands and drop subtitle pipeline`
- Working tree: docs-only edits on top of that commit (scenario matrix), uncommitted
- New doc: `references/scenario-matrix.md` (torrent content × existing media judgment matrix; linked from `SKILL.md` and `references/deployment.md`)
- Known CLI gap recorded in the matrix (S7): `deploy replace --scope season` fails when the target season folder does not exist; a new-season-to-existing-show path exists via `deploy new` with the season folder as candidate but is undocumented and untested live
- Standard pipeline:

```text
bind -> sync/stage -> organize -> nfo -> verify -> deploy -> sync(Done)
```

- Subtitles are **not** part of the standard pipeline right now.
- `task subtitles series|movie` remain standalone auxiliary CLI commands.
- Notion is now **MCP-free**; all Notion writes go through REST.

## 3. Next session should do this first

1. Read these files in order:
   - `skills/media-curator/SKILL.md`
   - `skills/media-curator/references/workflow.md`
   - `skills/media-curator/references/path-contract.md`
   - `skills/media-curator/references/api.md`
   - `skills/media-curator/references/deployment.md`
   - `skills/media-curator/scripts/README.md`
2. Run:

```bash
uv run --project skills/media-curator/scripts media-curator --help
uv run --project skills/media-curator/scripts media-curator notion --help
```

3. Run validation before changing anything:

```bash
cd skills/media-curator/scripts
uv run pytest -q
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv build
uv lock --check
```

4. Check latest git history and status:

```bash
git status --short
git log --oneline -10
```

5. Ask the user for the pending subtitle workflow decision. Do **not** guess.

## 4. Pending user decision (resolved 2026-12-18)

User decision: **keep the frozen state**. Subtitles stay out of the standard
pipeline; `task subtitles series|movie` stay standalone; missing subtitles
never block Done; locale aliases unchanged (see below). Do not re-add
subtitles as a blocking Done requirement unless the user explicitly re-authorizes.

## 5. Canonical commands

Current CLI surface:

```text
status
inventory
qbittorrent list
qbittorrent export
notion list
notion set-status
notion set-context
notion attach-torrent
task bind
task sync
task stage
task nfo
task organize series
task organize movie
task subtitles series
task subtitles movie
task verify series
task verify movie
task deploy new
task deploy replace
```

No flat aliases are supported. Old names must not be reintroduced.

Run form:

```bash
uv run --project skills/media-curator/scripts media-curator <command>
```

## 6. Standard flow with current commands

### Bind

```bash
media-curator task bind \
  --notion-page <page-id> \
  --qbit-hash <hash> \
  --job-root <media-root> \
  --staging-root <staging> \
  --library-root <library> \
  --source-path <cli-source> \
  --qbit-name <torrent-name> \
  --job <job.json>
```

Effects:

- job `stage = download`
- CLI is the only `job.json` writer
- job id is deterministic from `qbit_hash[:12]`

### Sync

```bash
media-curator task sync --job <job.json> [--dry-run]
```

Notion evidence transitions written by `task sync` only:

```text
下載完成
完成
阻塞
```

Judgment statuses written only by:

```bash
media-curator notion set-status <page-id> 下載中 | 整理中 | 驗證中
```

Notion attachments/context written only by:

```bash
media-curator notion set-context <page-id> --file <context-file>
media-curator notion attach-torrent <page-id> <torrent-file>
```

No path writes `備注`.
No path creates a Notion row.
No path uses Notion MCP.

### Stage

```bash
media-curator task stage \
  --source-path <cli-source> \
  --staging-root <staging> \
  --job <job.json> \
  [--dry-run]
```

Effects:

- plain copy
- never deletes source
- no checksum
- failure is blocking
- job `stage = stage`

### Organize

Series:

```bash
media-curator task organize series \
  <staging_root> <organize_output_root> \
  --mapping <episode-map.json> \
  --job <job.json>
```

Movie:

```bash
media-curator task organize movie \
  <staging_root> <candidate_root> \
  --folder-name <movie-folder> \
  --job <job.json>
```

Rules:

- series episodes preserve original video basename
- series episodes live under `Season NN/`
- specials go to `Season 00/`
- movie preserves user-provided folder/file name
- no movie NFO generation
- artwork stays at series/movie root
- unknown non-main files go to `EXTRA/`
- subtitles are not moved by organize
- `--transfer move|copy`, default `move`
- `--no-subs` was removed

### NFO

```bash
media-curator task nfo <candidate_root> \
  --mapping <episode-map.json> \
  --job <job.json> \
  [--force]
```

Effects:

- series only
- updates `nfo_status = complete`
- does not advance job stage
- `--force` only after approved mapping correction

### Verify

Series:

```bash
media-curator task verify series <candidate_root> \
  --mapping <episode-map.json> \
  --job <job.json>
```

Movie:

```bash
media-curator task verify movie <candidate_root> \
  --folder-name <movie-folder> \
  --job <job.json>
```

Effects:

- series verify checks videos, NFOs, NFO season/episode/title
- movie verify checks folder and exactly one video
- success writes `verify_status = passed`
- deploy requires `verify_status = passed`

### Deploy

New:

```bash
media-curator task deploy new \
  --candidate-root <item> \
  --destination-root <library-target> \
  --job <job.json>
```

Replace:

```bash
media-curator task deploy replace \
  --candidate-root <item> \
  --target-root <existing-show> \
  --scope season|series \
  --season <n> \
  --job <job.json> \
  [--allow-partial-replacement]
```

Rules:

- deploy requires `verify_status = passed`
- user approval required for every deploy
- season replacement is the default
- whole-series replacement needs explicit approval
- partial replacement is blocked unless flag is explicitly set
- backups are never deleted automatically

### Done

```text
完成 = organize + NFO/local path verify + Notion status update
```

TMM scrape and Jellyfin scan are optional post-Done and never roll back `完成`.

## 7. Canonical path vocabulary

Use only these names in docs and code:

```text
job_root
job.json
staging_root
library_root
source_path
organize_output_root
candidate_root
destination_root
target_root
qbit_host_path / live qBittorrent content_path (evidence only, not persisted)
```

Job file layout:

```text
<job_root>/.media-curator/jobs/<job_id>/job.json
```

Do not resurrect:

```text
campaign
campaign_root
media_root as a required bind field
cli_source_path
qbit_content_path as a job field
agent_content_path
--campaign
--campaign-root
```

`status --source` is a source selector (`all|notion|qbittorrent|job`), not a path.

## 8. Canonical job schema

Required:

```json
{
  "job_id": "...",
  "stage": "download|stage|organize|verify|done",
  "job_root": "...",
  "staging_root": "...",
  "library_root": "...",
  "notion_page_id": "...",
  "qbit_hash": "..."
}
```

Optional mutable lifecycle keys:

```text
qbit_name
source_path
tmdb_id
media_type
folder_name
episode_map_path
organize_output_root
candidate_root
destination_root
target_root
verify_status
nfo_status
subtitle_status
blockers
```

Rules:

- unknown keys are rejected
- roots cannot be changed through generic update
- CLI is the only writer
- stage is monotonic: `download < stage < organize < verify < done`
- rebinding to different `notion_page_id` or `qbit_hash` is refused

## 9. Notion tracker contract

Unified tracker fields:

```text
名稱
類型
季度
發佈年份
狀態
Context
Torrent 檔案
TMDB ID
備注
```

Notion status values:

```text
待決定
待下載
下載中
下載完成
整理中
驗證中
完成
阻塞
```

Legacy/unused Notion values still possibly present in live DB:

```text
待字幕
待配對
RSS
```

No standard task writes those legacy values.

Known tracker IDs:

```text
Media Tracker data source: 428494c3-1912-81c9-bc35-000b5d0b5b22
Old anime tracker DB: 1dd494c3-1912-80a0-bdba-000bfcd8a2f7
Old movie tracker DB: 2a4494c3-1912-8181-a2d6-000b88da10cc
```

The old trackers must be kept active as provenance. Do not archive or trash them.

Migration state from earlier work:

- Old rows were copied into the unified tracker.
- `完成` was preserved without downgrade.
- `Context` is reserved for campaign/job machine state only.
- Verify current live counts before doing live work; do not trust remembered counts.

## 10. Environment / credentials

Env prefix is `MC_`.

Notion:

```text
MC_NOTION_TOKEN
MC_NOTION_DATA_SOURCE_ID
```

qBittorrent:

```text
MC_QBIT_URL
MC_QBIT_AUTH=auto|none|cookie|bearer
MC_QBIT_API_KEY
MC_QBIT_USER
MC_QBIT_PASSWORD
MC_QBIT_PROXY_USER
MC_QBIT_PROXY_PASSWORD
```

Job root:

```text
MC_JOB_ROOT
```

`.env` sample lives at:

```text
skills/media-curator/scripts/.env.sample
```

Secrets never go into:

```text
job.json
Context
SKILL.md
references/**
README
config.example.jsonc
```

`config.example.jsonc` is documentation only. The CLI does not read it.

Notion file upload constraints:

```text
only .torrent files
max 20 MiB
filename <= 100 chars
API version 2026-12-01
```

## 11. File map

Skill docs:

```text
skills/media-curator/SKILL.md
skills/media-curator/references/api.md
skills/media-curator/references/deployment.md
skills/media-curator/references/flowchart.md
skills/media-curator/references/jellyfin-naming.md
skills/media-curator/references/job.md
skills/media-curator/references/notion-schema.md
skills/media-curator/references/path-contract.md
skills/media-curator/references/workflow.md
```

Worker code:

```text
skills/media-curator/scripts/media_curator/cli.py
skills/media-curator/scripts/media_curator/job.py
skills/media-curator/scripts/media_curator/status.py
skills/media-curator/scripts/media_curator/sync.py
skills/media-curator/scripts/media_curator/verification.py
skills/media-curator/scripts/media_curator/features/
skills/media-curator/scripts/media_curator/services/
```

Tests:

```text
skills/media-curator/scripts/tests/unit/
```

## 12. Scenario matrix status

Already documented partial matrix in:

```text
skills/media-curator/references/deployment.md
```

Current known coverage:

- single new media absent destination: supported
- existing media replaced by different release group: supported after explicit replace approval
- existing media minor update/additional files: allowed only as whole-scope replacement or with `--allow-partial-replacement`
- finished collection: supported as one staging release with mapping
- active/on-air RSS: blocked
- multi-season pack: manual unless mapping is clean
- multi-movie torrent: blocked
- multi-series collection torrent: manual/blocked

Next major deliverable:

1. ~~Ask user for subtitle workflow/locale policy~~ — resolved: keep frozen state.
2. ~~Build a detailed existing-media scenario matrix~~ — done: `references/scenario-matrix.md`.
3. Next candidates: live canary run of the S7 new-season path, and per-scenario doc/CLI fixes it surfaces.

## 13. Explicit non-goals

Do not implement or suggest:

- Notion MCP integration
- automatic creation of missing Notion rows
- automatic adoption of unmatched qBit torrents
- TMM API automation
- local library index/cache mapping
- subtitle step as a standard blocking pipeline step unless user re-authorizes
- deep automation for on-air/RSS partial seasons
- multi-movie torrent splitting unless user explicitly asks
- SMB rename assumptions/hardlink support

## 14. Known risks / caveats

- No live end-to-end canary has been run against real qBittorrent, real Notion file upload, or a real Jellyfin library in this codebase yet.
- All current evidence is unit/integration-mock testing.
- dry-run `notion set-status/set-context/attach-torrent` intentionally does not require `MC_NOTION_TOKEN`; decide later if token should be required in dry-run.
- Multipart torrent filename edge cases still need RFC 5987 consideration.
- Live Notion may still have legacy select options; they are unused by code.

## 15. Before finishing any change

Run and report exact results:

```bash
cd skills/media-curator/scripts
uv run pytest -q
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv build
uv lock --check
```

Then sync docs if contract changed. Only commit when the user explicitly says commit.