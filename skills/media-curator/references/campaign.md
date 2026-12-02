# Campaign contract

The CLI is the sole writer of `campaign.json`. `task bind` creates or rebinds
it, `task stage` records staging, and `task organize`／`task verify`／
`task deploy` advance the stage after success. Never edit the file by hand.

Location:

```text
<media root>/.media-curator/campaigns/<campaign-id>/
```

Files:

```text
campaign.json
episode-map.json
inventory.json
plan.json
events.jsonl
reports/
```

Required `campaign.json` keys:

```json
{
  "campaign_id": "uuid",
  "stage": "download",
  "media_root": "/path",
  "staging_root": "/path",
  "library_root": "/path",
  "notion_page_id": "uuid",
  "qbit_hash": "hash",
  "qbit_name": "torrent name",
  "qbit_content_path": "/host/path",
  "tmdb_id": 123,
  "created_at": "ISO-8601",
  "updated_at": "ISO-8601"
}
```

## Bind

```bash
media-curator task bind --notion-page <page-id> --qbit-hash <hash> \
  --media-root <media-root> --staging-root <media-staging> \
  --library-root <library-root> \
  [--campaign <campaign.json>] [--dry-run]
```

The default campaign path is
`<media-root>/.media-curator/campaigns/<campaign-id>/campaign.json`.

Rebinding to a different `notion_page_id` or `qbit_hash` is refused; fixing a bad bind means deleting or renaming the campaign file, a visible action.

Allowed stages:

```text
download
stage
organize
verify
done
```

`replace` is a deploy scope, not a campaign stage. `task deploy` advances the
stage to `done`.

Keep the campaign on the shared media root. Do not create a second local copy.
