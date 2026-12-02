# Service contracts

## qBittorrent

Environment:

```text
QBIT_URL
QBIT_USERNAME
QBIT_PASSWORD
```

CLI:

```bash
media-curator qbit-list
media-curator qbit-export <hash> <path>
```

Complete states:

```text
uploading
stalledUP
forcedUP
queuedUP
pausedUP
stoppedUP
```

Require `progress == 1` and `completion_on > 0`.

## Notion

- Use Notion MCP for page reads, status updates, Context updates, and file upload.
- Use database `428494c3-1912-81c9-bc35-000b5d0b5b22`.
- Re-fetch pages before downloading attached files.
- Never expose tokens.

## tinyMediaManager

- Manual only.
- Do not call its API.
- Optional after `完成`.

## Jellyfin

- Optional after `完成`.
- May be triggered by the agent or the user.
- Do not block `完成` on Jellyfin results.
