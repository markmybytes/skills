# Service API reference

## Notion

The bundled client is `media_curator.services.notion.NotionClient`. It pins
`Notion-Version: 2026-03-11` and supports page reads, property updates, and
data-source queries.

- Agent interaction may use Notion MCP.
- Long-running worker uses the REST client.
- Only one writer may update release status at a time.
- Update status fields; do not rewrite page body content.
- Respect `Retry-After` on 429/529 responses.
## qBittorrent

The bundled client is `media_curator.services.qbittorrent.QBitClient`. It handles
login cookies, torrent listing, completion checks, and `.torrent` upload.

Use the WebAPI for:

- Adding a stored `.torrent` file.
- Reading hash, progress, state, and content path.
- Polling completion.
- Deleting the torrent only after campaign evidence is persisted.

No webhook is assumed; poll the API.
## tinyMediaManager

tinyMediaManager is a manual checkpoint. Do not call its API from the agent or
worker.

Ask the user to perform the TMM work manually in this order:

```text
update → scrape → readNfo → rename → writeNfo
```

NFO remains the episode-number authority. `readNfo` restores explicit numbers
after scraping. Keep the show unlocked during the re-read, and resume automation
only after the user confirms TMM finished.
## Jellyfin

The bundled client is `media_curator.services.jellyfin.JellyfinClient`. It handles
library refresh and item queries with verification fields.

- Enable NFO metadata reading.
- Refresh metadata after NFO or filename changes.
- Query the library to verify the result.
- Treat the Jellyfin API key as an admin secret.
## Unknown file validation

The CLI uses extension matching as a fast path. For unknown extensions, provide
`ffprobe` in the worker image or keep the file blocked.
