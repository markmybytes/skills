# init — workspace setup and verification

`init` is the first command to run on any host, and again whenever the
environment is suspect. It is idempotent. This page says what it does, who
is responsible for what, and what to do with each result.

## First-time setup

No `MC_JOB_ROOT` resolves on this host: no real env, no `MC_ENV_FILE`, no
CWD `.env`, no home file. This does not prove the job root is missing. The
job root may already exist on the share, and this host simply lacks the
setting. Do not conclude "not inited" from this alone.

1. Ask the user one question: set up a new job root, or use an existing
   one?
2. Ask for the share root path on this host: the directory that holds
   `.media-curator/`, or the directory where it should be created. Accept
   what the user gives. Do not guess a path or suggest a directory name.
3. Run `init --job-root <that path>`. It seeds the home file with
   `MC_JOB_ROOT`, and the share file with secret placeholders when absent.
   It never overwrites.
4. Report the checks. Missing secrets: tell the user which keys to fill in
   the share file. Never invent values.
5. Continue with the CONTEXT.md fill flow below.

## Run

```bash
init --job-root <job-root> [--library-root <Destination value>=<path>]... [--live]
```

Env files never live inside the skill package — upgrades replace the
package. Two files exist on every setup:

- Per-host home file. It holds only `MC_JOB_ROOT=<this host's mount of
  the share root>`. Windows: `%APPDATA%\media-curator\.env`.
  Elsewhere: `~/.config/media-curator/.env` or
  `$XDG_CONFIG_HOME/media-curator/.env`.
- Shared file `<job_root>/.media-curator/.env`. It holds secrets and
  endpoints only: `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`,
  `MC_QBIT_URL`, and the qBittorrent auth variables. It never holds
  `MC_JOB_ROOT`.

Load order: real environment > `MC_ENV_FILE` > CWD `.env` > home file >
share file. Earlier sources win. A later file never overrides an earlier
one. `init` seeds the home file (`MC_JOB_ROOT` line) and the share file
(secret placeholders) when absent. It never overwrites. It reports
mismatches: a different `MC_JOB_ROOT` value, or `MC_JOB_ROOT` found in
the share file.

`init` also reports `top_level_dirs`: the non-dot directories directly
under the job root.

## Division of responsibility

| Step | CLI (mechanical) | Agent (judgment) |
|---|---|---|
| Job root | Verify it exists and is a directory. Fail loudly if not. | Interpret the failure: wrong mount, wrong path style, or the share is not mounted on this host. |
| `.media-curator/jobs` and `.media-curator/staging` | Create when missing. Report created vs already present. | Nothing to judge — but note a stale tree from a previous attempt. |
| Top-level directories | Report `top_level_dirs`: non-dot directories directly under the job root. | Ask the user about every listed directory (see below). |
| Library roots | Verify each `--library-root` value exists. Fail per key. Repeat flags append roots in order. | Use the `library_root/<Destination value>` entries in `CONTEXT.md`. Compose `<MC_JOB_ROOT> + <relative path>`, verify each composite with a live listing, and pass one `--library-root <Destination value>=<path>` per mapped value. |
| Env vars | Report `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`, `MC_QBIT_URL` presence. Report `MC_JOB_ROOT` source. | Missing vars mean the share file lacks values on this host. Tell the user which keys to fill, never invent values. |
| Env files | Seed the home file (`MC_JOB_ROOT` line) and the share file (secret placeholders) when absent. Never overwrite. Report every env file found, seeded paths, and mismatches. | After seeding, tell the user which secret keys to fill in the share file. Never invent values. Re-run init to verify. |
| Live ping (`--live`) | Query Notion (1 page) and qBit (torrent list). Report ok or the error text. | Interpret: 401 = bad token. DNS failure = wrong host. Refused = service down. Report to the user. Do not retry blindly. |
| ffmpeg | Report presence only. Never an error. | If absent: fine for v1 (probe/frames degrade). Say so once. |
| CONTEXT.md | Copy the packaged skeleton when absent. | If the skeleton carries the `STATUS: template` marker, complete it before the first task (below). |

## After init: fill CONTEXT.md

When the copied skeleton still carries `STATUS: template`, the agent
completes it before any task:

1. Read the `top_level_dirs` report: non-dot directories directly under
   the job root. Init excludes dot-prefixed names because they belong to
   the skill's own namespace.
2. Ask the user about every listed directory. Do not infer a mapping from
   a name, from its contents, or from any example in this document. For
   each directory, the user states either the Destination value it
   serves, or that it is not a library. Ask even when the name looks
   obvious. Ask about all of them, not only the ones you expect to
   matter.
3. Fill the `## Environment` block from the answers: one
   `library_root/<Destination value>` line per mapped value, share-relative
   paths only, a `verified:` date. List several roots for one value only
   when the user says the value spans them (first = default deploy, all =
   search space). A union filesystem that presents one root is one root.
   Record only what the skill's mechanics need — no inventory counts, no
   top-level listings.
4. Fill `## Host notes` for this PC: mount point, reachable/ignore sites.
5. Delete the `STATUS: template` line. Nothing else changes.

The user approves the resulting block before anything relies on it. Re-run
`init` afterwards: it must report `already present` for the context file.

## Stop conditions specific to init

- job_root missing or not a directory.
- Any `--library-root` composite missing.
- Required env var absent (the env verification always runs, with or without `--live`).
- The user has not approved the CONTEXT.md Environment block.
- The user has not answered for every listed top-level directory.
