# Deployment contract

Path names come from `references/path-contract.md`.

## Supported execution

- Local filesystem.
- SMB or network mount exposed as a normal filesystem path.
- Windows, macOS, or Linux agent hosts.

## Required paths

- `source_path` for this host, opened directly or through an SMB mount.
- `staging_root`.
- `candidate_root` outside the active Jellyfin library.
- `library_root`.
- `job_root`.

## Notion setup

- REST base `https://api.notion.com`; every request sends
  `Notion-Version: 2026-12-01`.
- Create a Notion internal integration and put its token in `MC_NOTION_TOKEN`
  in `scripts/.env`.
- Set `MC_NOTION_DATA_SOURCE_ID` in the same file. Nothing Notion-related goes
  in `config.example.jsonc`.
- Share database `428494c3-1912-81c9-bc35-000b5d0b5b22` with the integration.
  Without the share, reads and writes fail.
- Required capability covers page reads, status and `Context` updates, and file
  upload, which serve `notion list`, `notion set-status`, `notion set-context`,
  and `notion attach-torrent`.
- Tokens stay in `.env`; never place them in prompts, job state, or `Context`.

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
  --job <job.json> [--dry-run]
```

Existing item, season scope:

```bash
media-curator task deploy replace \
  --candidate-root <item> \
  --target-root <existing-target> \
  --scope season --season <n> \
  --job <job.json> [--allow-partial-replacement]
```

Existing item, whole-series scope:

```bash
media-curator task deploy replace \
  --candidate-root <item> \
  --target-root <existing-target> \
  --scope series \
  --job <job.json>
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
| Existing media, minor update or additional files | **待同步（scenario-review 決定 #3/#4）** — 本行將隨 CLI 批次改寫為 Manual＋`--delete` 語義 | Supported only as a whole-scope replacement | CLI blocks by default unless the candidate is a superset or `--allow-partial-replacement` is passed |
| Finished multi-episode collection | Supported | One staging root with per-file mapping |
| Active / on-air RSS | Blocked | Wait for the collection to finish |
| One torrent with multiple TV seasons | Ambiguous / manual | Allowed only when the release maps cleanly to one Notion row |
| One torrent with multiple movies | Blocked | Split the release first |

The full torrent-content × existing-media judgment matrix (entry step, agent
checks, approval, commands, Notion behavior, failure path, done condition) is
in `references/scenario-matrix.md`.
