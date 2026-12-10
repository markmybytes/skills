# Campaign contract

The CLI is the sole writer of `campaign.json`. `task bind` creates or rebinds
it, task commands read it, and successful task commands advance the recorded
stage. Never edit the file by hand.

Location:

```text
<campaign_root>/.media-curator/campaigns/<campaign_id>/campaign.json
```

`campaign_root` normally resolves to the media root. A root that does not
resolve to `.media-curator/campaigns/<campaign_id>/campaign.json` is an error.
See `references/path-contract.md`.

## Files

```text
<campaign_root>/.media-curator/campaigns/<campaign_id>/
├─ campaign.json       # CLI-written
├─ episode-map.json    # agent-written
└─ inventory.json      # agent-written inventory output
```

The CLI writes only `campaign.json`. It does not create `plan.json`,
`events.jsonl`, or `reports/`. Any extra review notes are agent-written and are
never read by the CLI.

## Keys

Required:

```json
{
  "campaign_id": "uuid",
  "stage": "download",
  "campaign_root": "/path/media",
  "staging_root": "/path/staging",
  "library_root": "/path/library",
  "notion_page_id": "uuid",
  "qbit_hash": "hash"
}
```

Optional:

```text
qbit_name
qbit_content_path
agent_content_path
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

Unknown keys are rejected. `media_root` and `source` are deprecated aliases for
`campaign_root` and `agent_content_path`; they are not written by current CLI
versions.

## Bind

```bash
media-curator task bind \
  --campaign-root <campaign-root> \
  --staging-root <staging-root> \
  --library-root <library-root> \
  --qbit-hash <hash> \
  --notion-page <page-id> \
  [--agent-content-path <agent-content-path>] \
  [--qbit-content-path <qbit-content-path>] \
  [--qbit-name <torrent-name>] \
  [--tmdb-id <id>] \
  [--campaign <campaign.json>]
```

Rebinding to a different `notion_page_id` or `qbit_hash` is refused. Fixing a
bad bind means deleting or renaming the campaign file, a visible action.

## Stages

```text
download < stage < organize < verify < done
```

The ladder is monotonic; regressions are refused.

- `task stage` records `stage`.
- `task organize` records `organize`.
- `task verify` records `verify` and `verify_status`.
- `task nfo` and `task subtitles` update `nfo_status` and `subtitle_status` but
  do not advance the stage.
- `task deploy` requires `verify_status == "passed"` and records `done`.

`replace` is a deploy scope, not a campaign stage.
