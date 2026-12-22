# init — workspace setup and verification

`init` is the first command to run on any host, and again whenever the
environment is suspect. It is idempotent. This page says what it does, who
is responsible for what, and what to do with each result.

## Run

```bash
init --job-root <job-root> [--library-root 劇集=<path>] [--library-root 電影=<path>] [--live]
```

## Division of responsibility

| Step | CLI (mechanical) | Agent (judgment) |
|---|---|---|
| Job root | Verify it exists and is a directory. Fail loudly if not. | Interpret the failure: wrong mount, wrong path style, or the share is not mounted on this host. |
| `.media-curator/jobs` and `.media-curator/staging` | Create when missing. Report created vs already present. | Nothing to judge — but note a stale tree from a previous attempt. |
| Library roots | Verify each `--library-root` value exists. Fail per key. | Derive the values: read the `library_roots` entries in `CONTEXT.md`, compose `<MC_JOB_ROOT> + <relative path>`, verify each composite with a live listing, and pass them as flags. |
| Env vars | Report `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`, `MC_QBIT_URL` presence. | Missing ones mean `.env` is not set up on this host — tell the user which to fill, never invent values. |
| Live ping (`--live`) | Query Notion (1 page) and qBit (torrent list). Report ok or the error text. | Interpret: 401 = bad token. DNS failure = wrong host. Refused = service down. Report to the user. Do not retry blindly. |
| ffmpeg | Report presence only. Never an error. | If absent: fine for v1 (probe/frames degrade). Say so once. |
| CONTEXT.md | Copy the packaged skeleton when absent. | If the skeleton carries the `STATUS: template` marker, complete it before the first task (below). |

## After init: fill CONTEXT.md

When the copied skeleton still carries `STATUS: template`, the agent
completes it before any task:

1. Discover the environment live: list the share root through this host's
   mount, identify the library roots and their 類型 mapping.
2. Fill the `## Environment` block: share-relative paths only, comma-ordered
   roots (first = default deploy, all = search space), a `verified:` date.
   Record only what the skill's mechanics need — no inventory counts, no
   top-level listings.
3. Fill `## Host notes` for this PC: mount point, reachable/ignore sites.
4. Delete the `STATUS: template` line. Nothing else changes.

The user approves the resulting block before anything relies on it. Re-run
`init` afterwards: it must report `already present` for the context file.

## Stop conditions specific to init

- job_root missing or not a directory.
- Any `--library-root` composite missing.
- Required env var absent (the env verification always runs, with or without `--live`).
- The user has not approved the CONTEXT.md Environment block.
