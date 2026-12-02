# Deployment reference

## Topology

```text
Compose network
n8n (optional) → media-worker → qbittorrent
                           ├→ jellyfin
                           ├→ tinymediamanager
                           └→ agent harness
```

The bundled Python tool is the worker core. Service adapters may be added later.

## Shared paths

Mount the same host paths into every container that needs them:

```text
/srv/media/downloads
/srv/media/staging
/srv/media/library
/srv/media/campaigns
```

Use identical absolute paths inside containers so hardlinks and atomic renames
behave predictably.

## Permissions

- Align `PUID` and `PGID` across qBittorrent, Jellyfin, tinyMediaManager, and the
  worker.
- Do not use root to bypass permission errors.
- Confirm the worker can create NFOs and sidecars in the library.

## Transfer choice

| Situation | Mode |
|---|---|
| Same filesystem, keep qBittorrent seeding | `hardlink` |
| Different filesystem | `copy` |
| Source no longer needed | `move` |

Docker does not make cross-filesystem copies instant.

## n8n

n8n is optional. Use it for schedules, webhooks, and notifications only. The
worker owns job state, retries, idempotency, and media operations.

Do not mount `docker.sock` into n8n or the worker.

## Secrets

Store API keys and tokens in environment variables or host secret files. Never
place them in Notion, `episode-map.json`, reports, or logs.
