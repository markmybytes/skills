# init — workspace setup and verification

`preflight` reports the runtime data root state. Run `init` when it asks, and again
whenever the environment is suspect. `init` is idempotent. This page says
what it does, who is responsible for what, and what to do with each result.

## First-time setup

`preflight` returns the setup steps as its `message`. Follow it.

When you ask the user for the runtime data root path, recommend the
library root (the media share root) so `.media-curator/` lives under it
by default. `preflight` and `init` recommend this placement. The runtime-root
question is one question with one answer that covers both:
`new: <share-root path>` or `existing: <path>`.

Hard rule: when `no_runtime_root`, go straight to the user with the two
questions (new root or existing, and this host's share-root path). Never search the
host's drives, home directory, or temp folders for an existing root.

Setup runs once per host. Stage 0 order: `init --runtime-root` → user
hand-edits secrets → one-time CONTEXT interview → `context init` →
`init --live` verification.

## Run

Run the CLI from the skill's `scripts/` directory with `uv run media-curator <command>` (equivalently `python -m media_curator <command>`). Never install anything.

```bash
init --runtime-root <runtime-root> [--qbit-mount <path>] [--library-root <Destination value>=<path>]... [--live]
context init --file <CONTEXT.md> [--library-root <Destination value>=<path>]... [--note <line>]...
```

Env files never live inside the skill package — upgrades replace the
package. Two files exist on every setup:

- Per-host config `~/.config/media-curator/config.json` on all platforms. It
  holds per-host facts only:

  ```json
  {"runtime_root": "<this host's mount of the share root>", "qbit_mount": "<this host's mount of the qBit download root>"}
  ```

  Two keys only, no comments.
- Shared env `<runtime_root>/.media-curator/.env`. It holds secrets and
  endpoints only: `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`,
  `MC_QBIT_URL`, and the qBittorrent auth variables. It never holds per-host
  facts.

Secrets never flow through chat. Point the user at the share env file and the
line for each secret key. The user types them there. The agent never asks the
user to paste a secret and never writes one.

Load order for secrets: real environment > share env
(`<runtime_root>/.media-curator/.env`). Earlier sources win. No environment
variable overrides `config.json`.

`--runtime-root` overrides the config value at invocation
(`runtime_root_source`: `flag` or `config`).

`init` seeds the share env from `env.sample` minus per-host keys (secret
placeholders) when absent, and seeds `config.json` with a JSON merge that
never overwrites an existing key. `--qbit-mount` fills `qbit_mount` when the
key is absent. It reports missing config keys.

`init` also reports `top_level_dirs`: the non-dot directories directly
under the runtime data root.

## Preflight states

`preflight` reports one of five states:

| State | Meaning | Next step |
|---|---|---|
| `no_runtime_root` | `runtime_root` is not set in `config.json` and the invocation passes no `--runtime-root` flag | Ask the user for the runtime root path, then run `init --runtime-root <path>` |
| `runtime_root_missing` | The configured path is not an existing directory | Ask the user to state this host's mount path |
| `needs_init` | The root exists, `.media-curator/` is missing | Ask the user to approve the path, then run `init --runtime-root <path>` |
| `needs_context` | `CONTEXT.md` is missing or still has `STATUS: template` | Fill CONTEXT.md through the interview, then `context init` |
| `ready` | Setup is complete | Report the observed state and suggest one next step |

`preflight` returns a v3 payload with these top-level keys: `state`,
`message`, `runtime_root`, `runtime_root_source` (`config` | `flag` | `null`),
`context` (`{path, filled}` | `null`), `top_level_dirs`, `config`
(`{ok, missing[]}` | `null` — null when no runtime root), `capabilities`
(`ffmpeg` always, `notion` and `qbittorrent` only with `--live`), and
`errors`. Runtime root existence stays encoded in the state. `config.missing`
does not duplicate it.

`config.missing` items carry where-to-fill hints, for example
`"MC_NOTION_TOKEN (real env or share env)"`, `"qbit_mount (config.json)"`,
or `"library_root/TV: /share/media/Series missing on this host"`.

`capabilities` entries are `{"ok": bool}` on success, plus `detail` only on
failure.

Ready sample:

```json
{
  "state": "ready",
  "message": "Host is ready. Report the observed state and suggest one next step. Write nothing before the user approves.",
  "runtime_root": "/share/media",
  "runtime_root_source": "config",
  "context": {"path": "/share/media/.media-curator/CONTEXT.md", "filled": true},
  "top_level_dirs": ["Movies", "TV"],
  "config": {"ok": true, "missing": []},
  "capabilities": {"ffmpeg": {"ok": true}},
  "errors": []
}
```

Config-missing sample:

```json
{
  "state": "ready",
  "message": "Host is ready. Report the observed state and suggest one next step. Write nothing before the user approves.",
  "runtime_root": "/share/media",
  "runtime_root_source": "flag",
  "context": {"path": "/share/media/.media-curator/CONTEXT.md", "filled": true},
  "top_level_dirs": ["Movies", "TV"],
  "config": {
    "ok": false,
    "missing": [
      "MC_NOTION_TOKEN (real env or share env)",
      "qbit_mount (config.json)",
      "library_root/TV: /share/media/Series missing on this host"
    ]
  },
  "capabilities": {
    "ffmpeg": {"ok": true},
    "notion": {"ok": false, "detail": "401 Unauthorized"},
    "qbittorrent": {"ok": false, "detail": "connection refused"}
  },
  "errors": []
}
```

`preflight --live` runs the Notion and qBittorrent pings (same as `init
--live`) and adds `notion` and `qbittorrent` entries under `capabilities`.
Without `--live`, `capabilities` holds `ffmpeg` only. All of it is
report-only and never fails a run.

`init --live` queries Notion and qBittorrent. It is the live verification
after CONTEXT setup: compare the mapped `library_root/<Destination value>` entries
with the live Notion `Destination` values. Report every unknown live value
and every stale mapping.

`context init` writes `CONTEXT.md` from the packaged template after the
one-time interview. It refuses when the file is already filled (no
`STATUS: template` marker). `--note <line>` appends one dated line for host
notes or rulings. `context init` writes no qBit line. The qBit-side root
arrives per torrent from the API (`save_path`). The per-host mount lives in
`config.json` as `qbit_mount`, seeded by `init --qbit-mount`.

## Division of responsibility

| Step | CLI (mechanical) | Agent (judgment) |
|---|---|---|
| Runtime data root | Verify it exists and is a directory. Fail loudly if not. | Ask the user for the path and recommend the library root (media share root) so `.media-curator/` sits under it by default. Interpret the failure: wrong mount, wrong path style, or the share is not mounted on this host. |
| `.media-curator/jobs` and `.media-curator/staging` | Create when missing. Report created vs already present. | Nothing to judge — but note a stale tree from a previous attempt. |
| Top-level directories | Report `top_level_dirs`: non-dot directories directly under the runtime data root. | Ask the user about every listed directory (see below). |
| Library roots | Verify each `--library-root` value exists. Fail per key. Repeat flags append roots in order. `--live` reports live Notion `Destination` values. | Use the `library_root/<Destination value>` entries in `CONTEXT.md`. Compose `<runtime_root> + <relative path>`, verify each composite with a live listing, and pass one `--library-root <Destination value>=<path>` per mapped value. Verify with `init --live`. An unmapped live `Destination` is a stop. |
| Secrets and config | Report `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`, `MC_QBIT_URL` presence and `config.missing` with its where-to-fill hints. Report `runtime_root_source` (`config` or `flag`). | Missing secrets mean the real env and share env lack values. Point the user at the share env file and line for each secret key. The user types them there. Missing `qbit_mount` or `library_root/<Destination>` means the user fills `config.json` or the library mapping. Never invent values and never accept secrets in chat. |
| Config and env files | Seed `config.json` by JSON merge and never overwrite an existing key. `--qbit-mount` fills `qbit_mount`. Seed the share env from `env.sample` minus per-host keys when absent. Report seeded paths. | After seeding, point the user at the share env file and the line for each secret key. The user types them there. Never invent values. Re-run init to verify. |
| Live ping (`--live`) | Query Notion (1 page) and qBit (torrent list). Report ok or the error text. | Interpret: 401 = bad token. DNS failure = wrong host. Refused = service down. Report to the user. Do not retry blindly. |
| Preflight `config` and `capabilities` | Report-only: `config` is `{ok, missing[]}` with where-to-fill hints per item (null when no runtime root). `capabilities` holds `ffmpeg` always. `preflight --live` adds `notion` and `qbittorrent`. Each entry is `{"ok": bool}` on success, plus `detail` only on failure. Never an error. | Read the report once. A missing config item names its file and key. Point the user there. A failed capability means setup is incomplete. |
| ffmpeg | Report presence only. Never an error. | If absent: fine for v1 (probe/frames degrade). Say so once. |
| CONTEXT.md | Copy the packaged skeleton when absent. `context init` writes it after the interview and refuses when already filled. | Run the one-time interview (below), then write the file with `context init`. Use `--note` for later additions. |

## After init: fill CONTEXT.md once

When the copied skeleton still carries `STATUS: template`, the agent
completes it before any task. This interview happens once. This interview is
the Stage 0 CONTEXT interview and is its own batched form: one numbered
question list covering every top-level directory is correct here. The "at
most one question" rule in `presentation.md` applies after init, during
observation and processing.

1. Read the `top_level_dirs` report: non-dot directories directly under
   the runtime data root. Init excludes dot-prefixed names because they belong to
   the skill's own namespace.
2. Ask the user about every listed directory. Do not infer a mapping from
   a name, from its contents, or from any example in this document. For
   each directory, the user states either the Destination value it
   serves, or that it is not a library. Ask even when the name looks
   obvious. Ask about all of them, not only the ones you expect to
   matter. When the user's answer differs from the directory name it
   answers for (different spelling, different language), echo both back
   and verify before writing. Never silently accept a mapping that does
   not visually match its directory. Ask for the qBit download root as
   this host mounts it, then
   seed it with `init --qbit-mount <path>`. It lives in `config.json`,
   not in CONTEXT.md.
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
- Required secret or config key absent (verification runs always, with or without `--live`).
- `context init` refuses because the file is already filled.
- A live Notion `Destination` value has no `library_root` mapping.
- The user has not approved the CONTEXT.md Environment block.
- The user has not answered for every listed top-level directory.
