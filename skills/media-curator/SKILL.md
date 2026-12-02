---
name: media-curator
description: Use when organizing downloaded anime or movies for Jellyfin, fixing episode or Season 00 numbering with NFOs, placing subtitle sidecars, verifying a media library, or updating a Notion release tracker. Trigger on media organization, episode mapping, Jellyfin, qBittorrent, tinyMediaManager, NFO, or Notion media status requests.
---

# Media Curator

## Purpose

Use agent judgment for episode identity and exceptions. Use deterministic code for
file operations, NFO generation, subtitle placement, and verification.

## Actor boundaries

| Actor | Owns |
|---|---|
| User | Target selection, torrent choice, subtitle acquisition, cover choice |
| Agent | Filename interpretation, episode/special mapping, ambiguity report |
| `media-curator` CLI | Inventory, file placement, NFOs, subtitle sidecars, local verification |
| qBittorrent | Download and seed state |
| tinyMediaManager | Metadata, artwork, final rename |
| Jellyfin | Library indexing and playback |
| Notion | Release intent and high-level status |

Do not search for torrents, subtitles, or cover art. Do not choose targets for the
user.

## Preconditions

Confirm all of these before changing files:

- One Notion row represents one torrent/release.
- `Torrent 名稱`, `Torrent Hash`, and `Torrent 檔案` are populated when available.
- qBittorrent reports completion and the content path is stable.
- Source, staging, and library paths are explicit.
- The destination filesystem and permissions are known.
- tinyMediaManager and Jellyfin endpoints are available.
- Secrets are read from environment or host config, never from Notion or logs.

The bundled tool lives in `scripts/`. Install once if needed:

```bash
uv sync --project scripts --extra dev
```

## Workflow

1. Read the Notion release row with Notion MCP. Record the page ID and raw
   `Torrent 名稱` without rewriting it.
2. Confirm qBittorrent completion. Ignore incomplete, checking, or moving states.
3. Snapshot the torrent file list, relative paths, and sizes before any torrent
   deletion.
4. Create a campaign directory and store `campaign.json` plus
   `episode-map.json` there.
5. Inventory the staged files:

   ```bash
   uv run --project scripts media-curator inventory <staging> > inventory.json
   ```

6. Build `episode-map.json`. Use `references/episode-map.md`. Stop for user
   confirmation when episode identity, season placement, or special numbering is
   ambiguous.
7. Preview NFO generation:

   ```bash
   uv run --project scripts media-curator nfo <staging> \
     --mapping episode-map.json --dry-run
   ```

8. Preview organization:

   ```bash
   uv run --project scripts media-curator organize <staging> <library> \
     --mapping episode-map.json --dry-run
   ```

9. Apply only after the preview is clean:

   ```bash
   uv run --project scripts media-curator organize <staging> <library> \
     --mapping episode-map.json --transfer hardlink
   ```

   Use `copy` across filesystems. Use `move` only when the source must be removed.
10. Run tinyMediaManager in this order: `update` → `scrape` → `readNfo` →
    `rename` → `writeNfo`. Keep the show unlocked while re-reading NFOs.
11. Verify local paths and NFO values:

    ```bash
    uv run --project scripts media-curator verify <library> \
      --mapping episode-map.json
    ```

12. Trigger one Jellyfin metadata refresh for the batch. Query Jellyfin and
    confirm the expected series, season, episode numbers, and playable paths.
13. Update Notion only after verification. Record status, blocked reason, last
    run, and report link. Do not rewrite page body content.

Read `references/workflow.md` for state transitions and failure handling.

## Safety rules

- Default to dry-run.
- Never overwrite a conflicting destination.
- Never delete source media or subtitles automatically.
- Reject absolute paths, `..`, backslashes, and symlink escapes.
- Unknown file types require deterministic validation before placement.
- Keep ambiguous mappings blocked; do not guess.
- Do not add `<lockdata>` unless Jellyfin hard-locking is explicitly required.
- Do not run long copies inside an agent tool call; hand them to the worker.
- Do not mount `docker.sock` into n8n or the worker.

## Current tool boundary

The bundled CLI implements `inventory`, `nfo`, `organize`, and `verify`.
qBittorrent and Jellyfin client libraries are bundled, but Notion and
tinyMediaManager adapters are not yet exposed through the CLI. Use approved
MCP/API tools for those steps, or stop and report the missing capability. Never
invent an endpoint or claim a service action succeeded without evidence.
## Output contract

A completed campaign should leave:

```text
campaign.json
episode-map.json
inventory.json
plan.json
events.jsonl
reports/
```

`完成` means files are organized, NFO numbers are correct, subtitles are checked,
tinyMediaManager has finished, and Jellyfin verification passed.
