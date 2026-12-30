# init — workspace setup and verification

`preflight` reports the runtime data root state. Run `init` when it asks, and again
whenever the environment is suspect. `init` is idempotent. This page says
what it does, who is responsible for what, and what to do with each result.

## First-time setup

`preflight` returns the setup steps as its `message`. Follow it.

When you ask the user for the runtime data root path, recommend the
library root (the media share root) so `.media-curator/` lives under it
by default. `preflight` and `init` recommend this placement.

Setup runs once per host. Stage 0 order: `init --runtime-root` → user
hand-edits secrets → one-time CONTEXT interview → `context init` →
`init --live` verification.

## Run

```bash
init --runtime-root <runtime-root> [--qbit-mount <path>] [--library-root <Destination value>=<path>]... [--live]
context init --file <CONTEXT.md> [--library-root <Destination value>=<path>]... [--note <line>]...
```

Env files never live inside the skill package — upgrades replace the
package. Two files exist on every setup:

- Per-host home file. It holds only `MC_RUNTIME_ROOT=<this host's mount of
  the share root>` and `MC_QBIT_MOUNT=<this host's mount of the qBit download
  root>`. Location: `~/.config/media-curator/.env` on all platforms.
- Shared file `<runtime_root>/.media-curator/.env`. It holds secrets and
  endpoints only: `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`,
  `MC_QBIT_URL`, and the qBittorrent auth variables. It never holds
  `MC_RUNTIME_ROOT` or `MC_QBIT_MOUNT`.

Secrets never flow through chat. The agent points at the share env file and
the line to change. The user hand-edits the secret there. The agent never
asks the user to paste a secret and never writes one.

Load order: real environment > `MC_ENV_FILE` > CWD `.env` > home file >
share file. Earlier sources win. A later file never overrides an earlier
one. `init` seeds the home file (`MC_RUNTIME_ROOT` line, plus `MC_QBIT_MOUNT`
from `--qbit-mount`) and the share file (secret placeholders) when
absent. It never overwrites. It reports mismatches: a different
`MC_RUNTIME_ROOT` value, or `MC_RUNTIME_ROOT` found in the share file.

`init` also reports `top_level_dirs`: the non-dot directories directly
under the runtime data root.

## Preflight states

`preflight` reports one of five states:

| State | Meaning | Next step |
|---|---|---|
| `no_runtime_root` | `MC_RUNTIME_ROOT` is not set on this host | Ask the user for the runtime root path, then run `init --runtime-root <path>` |
| `runtime_root_missing` | The configured path is not an existing directory | Ask the user to state this host's mount path |
| `needs_init` | The root exists, `.media-curator/` is missing | Ask the user to approve the path, then run `init --runtime-root <path>` |
| `needs_context` | `CONTEXT.md` is missing or still has `STATUS: template` | Fill CONTEXT.md through the interview, then `context init` |
| `ready` | Setup is complete | Report the observed state and suggest one next step |

Probe fields are report-only and never fail a run: `ffmpeg`, `qbit_env`
(with `qbit_env_source`: environment / MC_ENV_FILE / cwd .env / home env /
share env), `share_env`, `qbit_mount` (with `qbit_mount_source`).

`init --live` queries Notion and qBittorrent. It is the live verification
after CONTEXT setup: compare the mapped `library_root/<Destination value>` entries
with the live Notion `Destination` values. Report every unknown live value
and every stale mapping.

`context init` writes `CONTEXT.md` from the packaged template after the
one-time interview. It refuses when the file is already filled (no
`STATUS: template` marker). `--note <line>` appends one dated line for host
notes or rulings. `context init` writes no qBit line. The qBit-side root
arrives per torrent from the API (`save_path`). The per-host mount lives in
the home env file as `MC_QBIT_MOUNT`, seeded by `init --qbit-mount`.

## Division of responsibility

| Step | CLI (mechanical) | Agent (judgment) |
|---|---|---|
| Runtime data root | Verify it exists and is a directory. Fail loudly if not. | Ask the user for the path and recommend the library root (media share root) so `.media-curator/` sits under it by default. Interpret the failure: wrong mount, wrong path style, or the share is not mounted on this host. |
| `.media-curator/jobs` and `.media-curator/staging` | Create when missing. Report created vs already present. | Nothing to judge — but note a stale tree from a previous attempt. |
| Top-level directories | Report `top_level_dirs`: non-dot directories directly under the runtime data root. | Ask the user about every listed directory (see below). |
| Library roots | Verify each `--library-root` value exists. Fail per key. Repeat flags append roots in order. `--live` reports live Notion `Destination` values. | Use the `library_root/<Destination value>` entries in `CONTEXT.md`. Compose `<MC_RUNTIME_ROOT> + <relative path>`, verify each composite with a live listing, and pass one `--library-root <Destination value>=<path>` per mapped value. Verify with `init --live`. An unmapped live `Destination` is a stop. |
| Env vars | Report `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`, `MC_QBIT_URL` presence. Report `MC_RUNTIME_ROOT` and `MC_QBIT_MOUNT` source. | Missing vars mean the share file lacks values on this host. Point the user at the file and line for each missing key. Never invent values and never accept secrets in chat. |
| Env files | Seed the home file (`MC_RUNTIME_ROOT` line, plus `MC_QBIT_MOUNT` with `--qbit-mount`) and the share file (secret placeholders) when absent. Never overwrite. Report every env file found, seeded paths, and mismatches. | After seeding, point the user at the share file and the line for each secret key. The user hand-edits them there. Never invent values. Re-run init to verify. |
| Live ping (`--live`) | Query Notion (1 page) and qBit (torrent list). Report ok or the error text. | Interpret: 401 = bad token. DNS failure = wrong host. Refused = service down. Report to the user. Do not retry blindly. |
| Preflight probes | Report-only: ffmpeg availability, qBit env presence with its source, share env readability, `qbit_mount` presence with its source. Never an error. | Read the report once. Share env unreadable or qBit env absent means setup is incomplete. Point the user at the file. |
| ffmpeg | Report presence only. Never an error. | If absent: fine for v1 (probe/frames degrade). Say so once. |
| CONTEXT.md | Copy the packaged skeleton when absent. `context init` writes it after the interview and refuses when already filled. | Run the one-time interview (below), then write the file with `context init`. Use `--note` for later additions. |

## After init: fill CONTEXT.md once

When the copied skeleton still carries `STATUS: template`, the agent
completes it before any task. This interview happens once:

1. Read the `top_level_dirs` report: non-dot directories directly under
   the runtime data root. Init excludes dot-prefixed names because they belong to
   the skill's own namespace.
2. Ask the user about every listed directory. Do not infer a mapping from
   a name, from its contents, or from any example in this document. For
   each directory, the user states either the Destination value it
   serves, or that it is not a library. Ask even when the name looks
   obvious. Ask about all of them, not only the ones you expect to
   matter. Ask for the qBit download root as this host mounts it, then
   seed it with `init --qbit-mount <path>`. It lives in the home env
   file, not in CONTEXT.md.
3. Write the file with `context init`:

   ```bash
   context init --file <CONTEXT.md> \
     --library-root <Destination value>=<share-relative path>... \
     --note <dated line>...
   ```

   Each `library_root/<Destination value>` entry takes share-relative paths
   only. List several roots for one value only when the user says the value
   spans them (first = default deploy, all = search space). A union
   filesystem that presents one root is one root. `context init` writes no
   qBit line. Record only what the skill's mechanics need — no inventory
   counts, no top-level listings.
4. Verify with `init --live`: compare every live Notion `Destination`
   value against the mapped `library_root` keys. Report unknown values and
   missing mappings to the user.
5. Do not edit the template marker by hand. `context init` clears the marker
   when it writes the filled file. Later corrections use `context init --note`,
   one dated line each. It refuses to overwrite a filled file.

The user approves the resulting block before anything relies on it. Re-run
`init` afterwards: it must report `already present` for the context file.

## Stop conditions specific to init

- runtime_root missing or not a directory.
- Any `--library-root` composite missing.
- Required env var absent (the env verification always runs, with or without `--live`).
- `context init` refuses because the file is already filled.
- A live Notion `Destination` value has no `library_root` mapping.
- The user has not approved the CONTEXT.md Environment block.
- The user has not answered for every listed top-level directory.
