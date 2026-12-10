# Path contract

This file is the single source of truth for path vocabulary. Other documents
link here instead of redefining the names.

| Term | Meaning |
|---|---|
| `campaign_root` | Root that holds `.media-curator/campaigns/<campaign_id>/campaign.json`, normally the media root. The campaign file is `<campaign_root>/.media-curator/campaigns/<campaign_id>/campaign.json`. |
| `staging_root` | Media-side staging root. Per-release subpaths live under it, for example `<staging_root>/<release>/`. |
| `library_root` | Destination library parent. |
| `agent_content_path` | Local or SMB path of torrent content as read by the CLI. |
| `qbit_content_path` | Path on the qBittorrent host. Recorded for mapping only; never used directly by file operations. |
| `organize_output_root` | Parent where series organize output is written. The series directory is created under it. |
| `candidate_root` | Actual item directory after organize: `<organize_output_root>/<series dir>` for series, or `<movie library parent>/<movie folder>` for movies. Deploy consumes this path. |
| `destination_root` | New library path for `task deploy new`; it must not exist yet. |
| `target_root` | Existing library path for `task deploy replace`. |

## Composition

```text
campaign_root      <media root>
campaign.json      <campaign_root>/.media-curator/campaigns/<campaign_id>/campaign.json

staging_root       Z:/media/staging
agent_content_path Z:/downloads/<release>        # read by the CLI
qbit_content_path  /downloads/<release>          # qBit host only

series candidate   <organize_output_root>/<series dir>
movie candidate    <movie library parent>/<movie folder>
deploy new         candidate_root -> destination_root
deploy replace     candidate_root -> target_root
```

A wrong `campaign_root` is an error: the campaign must resolve at
`<campaign_root>/.media-curator/campaigns/<campaign_id>/campaign.json`, never
silently succeed.

For movies, `task organize movie`, `task subtitles movie`, and
`task verify movie` take the movie library parent as their positional path and
build the item path with `--folder-name`. The resulting `candidate_root` is
`<parent>/<movie folder>`.

## Not filesystem paths

- `status --source` selects which sources to query: `all`, `notion`,
  `qbittorrent`, or `campaign`. It is a source selector, not a path.
- `--scope` selects replacement scope: `season` or `series`.
- `--transfer` selects the organize transfer: `move` (default) or `copy`.
- `--season` is a season number, not a path.

The agent maps `qbit_content_path` to `agent_content_path` for the current
host. Only `agent_content_path` is passed to file operations.
