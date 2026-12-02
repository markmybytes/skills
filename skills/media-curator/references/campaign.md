# Campaign contract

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

Allowed stages:

```text
download
stage
organize
verify
replace
done
```

Keep the campaign on the shared media root. Do not create a second local copy.
