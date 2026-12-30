# media-curator context

STATUS: template — fill the Environment block before first use, then remove this marker.

Runtime instance, created by `media-curator init`: the adaptation layer
between the fixed skill foundation and this user's environment. Read fully
at session start. Entry format: one dated entry per line, never remove —
mark superseded. Per-show lessons are ordinary entries tagged
`show: <title>: <fact> (date)`. Full maintenance rules live in the skill's
`SKILL.md`.

## Environment

Skill-required environment = this host's mount (`MC_RUNTIME_ROOT`), the qBit
download root mount, and the Destination → library-root lookup below.
Library-root paths are share-relative. Compose absolute at runtime: `<this
host's mount of the share root> + <relative path>`. Never copy an absolute
path out of this block. Keys are the user's own values of the Notion
`Destination` select. The skill does not fix them. The user defines them, and
init records them only after the user answers.

```
share_root:        <identifier of the media share, not a mountable path>
qbit_download_root: <qBit download root as this host mounts it>
library_root/<Destination value>: <share-relative root(s), comma-ordered>
                     (first = default deploy; all = search space)
verified:          YYYY-MM-DD
```

<!-- Record only what the skill's mechanics need. Inventory counts and
     top-level listings rot — discover them live instead. -->

## Host notes

<!-- per-PC volatile state, true only on the named host -->

## Rulings

<!-- user-signed rules: R1 (signed: YYYY-MM-DD, source: ...): ... -->

## Pending

<!-- drafts awaiting user signoff. Never trusted, never executed -->

## Open

<!-- continuity: unfinished threads -->
