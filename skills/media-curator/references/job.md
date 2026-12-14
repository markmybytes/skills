# Job contract

The CLI is the sole writer of `job.json`. `task bind` creates or rebinds it, task
commands read it, and successful task commands advance the recorded stage. Agents
never hand-edit the file.

The job file is a local execution join record, not a Notion status tracker.
`狀態` in Notion stays the source of truth for status; the job file only records
what the CLI has executed on this host.

Location:

```text
<job_root>/.media-curator/jobs/<job_id>/job.json
```

`job_root` is the media root that holds
`.media-curator/jobs/<job_id>/job.json`. A root that does not resolve there is an
error, not an empty success. See `references/path-contract.md`.

## Files

```text
<job_root>/.media-curator/jobs/<job_id>/
├─ job.json             # CLI-written
├─ episode-map.json     # agent-written
└─ inventory.json       # agent-written inventory output
```

The CLI writes only `job.json`. It does not create `plan.json`, `events.jsonl`,
or `reports/`. Any extra review notes are agent-written and are never read by the
CLI.

## Keys

Required:

```json
{
  "job_id": "uuid",
  "stage": "download",
  "job_root": "/path/media",
  "staging_root": "/path/staging",
  "library_root": "/path/library",
  "notion_page_id": "uuid",
  "qbit_hash": "hash"
}
```

Optional:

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
subtitle_status        # auxiliary only; written by `task subtitles`
blockers
```

Unknown keys are rejected. Deprecated aliases are read for older job files
only; current CLI versions never write them.

`source_path` is the release path the CLI can open on this host, directly or
through an SMB mount. It is recorded by `task bind --source-path` and consumed by
`task stage --source-path`. The path qBittorrent reports on its own host is live
qBit evidence only; it is never persisted in job state.

## Bind

```bash
media-curator task bind \
  --job-root <job-root> \
  --staging-root <staging-root> \
  --library-root <library-root> \
  --qbit-hash <hash> \
  --notion-page <page-id> \
  [--source-path <source-path>] \
  [--qbit-name <torrent-name>] \
  [--tmdb-id <id>] \
  [--job <job.json>]
```

Rebinding to a different `notion_page_id` or `qbit_hash` is refused. Fixing a bad
bind means deleting or renaming the job file, a visible action.

## Stages

```text
download < stage < organize < verify < done
```

The ladder is monotonic; regressions are refused.

- `task stage` records `stage`.
- `task organize` records `organize`.
- `task verify` records `verify` and `verify_status`.
- `task nfo` updates `nfo_status` but does not advance the stage.
- `task subtitles` updates `subtitle_status` but does not advance the stage. It is
  an auxiliary standalone command, never a required pipeline step.
- `task deploy` requires `verify_status == "passed"` and records `done`.

`replace` is a deploy scope, not a job stage.
