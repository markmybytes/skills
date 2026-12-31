# init — workspace setup and verification

`preflight` reports the runtime data root state. Run `init` when it asks, and again
whenever the environment is suspect. `init` is idempotent. This page says
what it does, who is responsible for what, and what to do with each result.

## First-time setup

`preflight` returns the setup steps as its `message`. Follow it.

When you ask the user for the runtime data root path, recommend the media
share root so `.media-curator/` lives under it by default. `preflight` and
`init` recommend this placement.

Ask three path facts in ONE turn: this host's share-root mount (new or existing
runtime root) and the qBit-side download root (for example `/downloads`). Also
ask for this host's mount of that qBit-side root. Then run ONE command:
`init --runtime-root <path> --qbit-root <path> --qbit-mount <path>`. No
follow-up question and no second init invocation.

Hard rule: when `no_runtime_root`, go straight to the user for the runtime root
path. Never search the host's drives, home directory, or temp folders for an
existing root.

Setup runs once per host. Stage 0 order: `init --runtime-root <path> --qbit-root <path> --qbit-mount <path>`
→ user hand-edits secrets → `context init` writes the `CONTEXT.md` skeleton →
fill it and remove the template marker → `init --live` verification.

## Run

Run the CLI from the skill's `scripts/` directory with `uv run media-curator <command>` (equivalently `python -m media_curator <command>`). Never install anything.

```bash
init --runtime-root <runtime-root> [--qbit-root <path>] [--qbit-mount <path>] [--live]
context init --file <CONTEXT.md> [--note <line>]...
```

Env files never live inside the skill package — upgrades replace the
package. Two files exist on every setup: per-host config
`~/.config/media-curator/config.json` and shared env
`<runtime_root>/.media-curator/.env`. Shapes and keys: `formats.md`
(§Path vocabulary, §Context file).

Secrets never flow through chat. Point the user at the share env file and the
line for each secret key. The user types them there. The agent never asks the
user to paste a secret and never writes one.

Load order for secrets: real environment > share env. Earlier sources win. No
environment variable overrides `config.json`. `--runtime-root` overrides the
config value at invocation (`runtime_root_source`: `flag` or `config`).

`init` seeds the share env from `env.sample` minus per-host keys (secret
placeholders) when absent, and seeds `config.json` with a JSON merge that
never overwrites an existing key. `--qbit-root` fills `qbit_root` and
`--qbit-mount` fills `qbit_mount` when the key is absent. It reports missing config keys. `init` also reports
`top_level_dirs`: the non-dot directories directly under the runtime data root.

## Preflight states

`preflight` reports one of five states:

| State | Meaning | Next step |
|---|---|---|
| `no_runtime_root` | `runtime_root` is not set in `config.json` and the invocation passes no `--runtime-root` flag | Ask the user for the runtime root path, then run `init --runtime-root <path>` |
| `runtime_root_missing` | The configured path is not an existing directory | Ask the user to state this host's mount path |
| `needs_init` | The root exists, `.media-curator/` is missing | Ask the user to approve the path, then run `init --runtime-root <path>` |
| `needs_context` | `CONTEXT.md` is missing or still carries the template marker | Write it with `context init`, fill it, remove the template marker |
| `ready` | Setup is complete | Report the observed state and suggest one next step |

`preflight` returns a v3 payload with these top-level keys: `state`,
`message`, `runtime_root`, `runtime_root_source` (`config` | `flag` | `null`),
`context` (`{path, filled}` | `null`), `top_level_dirs`, `config`
(`{ok, missing[]}` | `null` — null when no runtime root), `capabilities`
(`ffmpeg` always, `notion` and `qbittorrent` only with `--live`), and
`errors`. Runtime root existence stays encoded in the state. `config.missing`
does not duplicate it.

`config.missing` items carry where-to-fill hints, for example
`"MC_NOTION_TOKEN (real env or share env)"`, `"qbit_root (config.json)"`, or
`"qbit_mount (config.json)"`.

When `config.missing` is non-empty, `preflight` exits 1 and its message ends with
`Setup incomplete. Ask the user for: <items> before any task.` The agent asks
and completes the missing items before any task. Missing secrets or `qbit_mount`
or `qbit_root` never stall mid-chain. Exit 0 with empty `config.missing` means fully ready.

`capabilities` entries are `{"ok": bool}` on success, plus `detail` only on
failure.

A ready payload has `state: "ready"`, `context.filled: true`, and `config.missing: []`.

`preflight --live` runs the Notion and qBittorrent pings (same as `init
--live`) and adds `notion` and `qbittorrent` entries under `capabilities`.
Without `--live`, `capabilities` holds `ffmpeg` only. All of it is
report-only and never fails a run.

`init --live` queries Notion and qBittorrent after CONTEXT setup: compare live
Notion `Destination` values with the top-level folders under the runtime root.
Report every live value whose folder `<runtime_root>/<Destination>` is missing.

`context init` writes the `CONTEXT.md` skeleton from the packaged template. It
refuses when the file is already filled (no template marker). `--note <line>`
appends one dated line. `context init` writes no qBit line. The qBit-side root
lives in `config.json` as `qbit_root` and this host's mount as `qbit_mount`,
seeded by `init --qbit-root` and `init --qbit-mount`. `save_path` arrives per
torrent from the API as evidence only.

## Division of responsibility

| Step | CLI (mechanical) | Agent (judgment) |
|---|---|---|
| Runtime data root | Verify it exists and is a directory. Fail loudly if not. | Ask the user for the path and recommend the media share root so `.media-curator/` sits under it by default. Interpret the failure: wrong mount, wrong path style, or the share is not mounted on this host. |
| `.media-curator/jobs` and `.media-curator/staging` | Create when missing. Report created vs already present. | Nothing to judge — but note a stale tree from a previous attempt. |
| Secrets and config | Report `MC_NOTION_TOKEN`, `MC_NOTION_DATA_SOURCE_ID`, `MC_QBIT_URL` presence and `config.missing` with its where-to-fill hints. Report `runtime_root_source` (`config` or `flag`). When `config.missing` is non-empty, `preflight` exits 1 and its message ends with `Setup incomplete. Ask the user for: <items> before any task.` | Missing secrets mean the real env and share env lack values. Point the user at the share env file and line for each secret key. Missing `qbit_mount` or `qbit_root` means the user fills `config.json`. Ask for and complete the missing items before any task. Never invent values and never accept secrets in chat. |
| Config and env files | Seed `config.json` by JSON merge and never overwrite an existing key. `--qbit-root` fills `qbit_root` and `--qbit-mount` fills `qbit_mount`. Seed the share env from `env.sample` minus per-host keys when absent. Report seeded paths. | After seeding, point the user at the share env file and the line for each secret key. The user types them there. Never invent values. Re-run init to verify. |
| Live ping (`--live`) | Query Notion (1 page) and qBit (torrent list). Report ok or the error text. | Interpret: 401 = bad token. DNS failure = wrong host. Refused = service down. Report to the user. Do not retry blindly. |
| ffmpeg | Report presence only. Never an error. | If absent: fine for v1 (probe/frames degrade). Say so once. |
| CONTEXT.md | `context init` writes the skeleton when absent and refuses when already filled. | Fill the plain memory file from `formats.md` (§Context file), then remove the template marker. Use `--note` for later additions. |

## Stop conditions specific to init

- runtime_root missing or not a directory.
- Required secret or config key absent (verification runs always, with or without `--live`).
- `context init` refuses because the file is already filled.
- A live Notion `Destination` value has no matching folder `<runtime_root>/<Destination>`.
- The `CONTEXT.md` template marker is still present.
