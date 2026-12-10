# Deployment contract

Path names come from `references/path-contract.md`.

## Supported execution

- Local filesystem.
- SMB or network mount exposed as a normal filesystem path.
- Windows, macOS, or Linux agent hosts.

## Required paths

- `agent_content_path` and its recorded `qbit_content_path`.
- `staging_root`.
- `candidate_root` outside the active Jellyfin library.
- `library_root`.
- `campaign_root`.

## Transfer rules

- qBittorrent to staging: `copy`. The qBittorrent source is never deleted.
- Organize within the media filesystem: `move` by default; `copy` is optional.
- No copy checksum or size verification.
- Stop when rename fails.

## Deploy

New item:

```bash
media-curator task deploy new \
  --candidate-root <item> \
  --destination-root <library-target> \
  --campaign <campaign.json> [--dry-run]
```

Existing item, season scope:

```bash
media-curator task deploy replace \
  --candidate-root <item> \
  --target-root <existing-target> \
  --scope season --season <n> \
  --campaign <campaign.json> [--allow-partial-replacement]
```

Existing item, whole-series scope:

```bash
media-curator task deploy replace \
  --candidate-root <item> \
  --target-root <existing-target> \
  --scope series \
  --campaign <campaign.json>
```

Rules:

- `destination_root` must not exist.
- Whole-series replacement needs explicit approval; default to season scope.
- The existing target is renamed to `.backup-YYYYMMDD-HHMMSS`; backups are
  never deleted automatically.
- Missing `tvshow.nfo`, season NFOs, episode NFOs at the same relative path, and
  artwork are inherited from the target.
- A failed promotion is rolled back to the target when possible.

## Case matrix

| Case | Verdict | How |
|---|---|---|
| Single new media, target does not exist | Supported | `task deploy new` |
| Existing media, different release group | Supported after explicit replace approval | `task deploy replace` |
| Existing media, minor update or additional files | Supported only as a whole-scope replacement | CLI blocks by default unless the candidate is a superset or `--allow-partial-replacement` is passed |
| Finished multi-episode collection | Supported | One staging root with per-file mapping |
| Active / on-air RSS | Blocked | Wait for the collection to finish |
| One torrent with multiple TV seasons | Ambiguous / manual | Allowed only when the release maps cleanly to one Notion row |
| One torrent with multiple movies | Blocked | Split the release first |
