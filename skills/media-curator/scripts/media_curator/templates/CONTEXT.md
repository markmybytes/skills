# media-curator context

Runtime instance, created by `media-curator init`. Read fully at session
start; maintain per the runtime-memory rule in the skill's `SKILL.md`.
One dated entry per line; never delete — mark superseded; user-stated rules
enter only after explicit confirmation.

## Environment

Skill-required environment = this host's mount (`MC_JOB_ROOT`) plus the
類型 → library-root lookup below. Paths are share-relative; compose
absolute at runtime: `<this host's mount of the share root> + <relative
path>`. Never copy an absolute path out of this block. 類型 values are
the Notion select enum — the only lookup keys this block supports.

```
share_root:        <identifier of the media share, not a mountable path>
library_root/<類型>: <share-relative root(s), comma-ordered>
                     (first = default deploy; all = search space)
verified:          YYYY-MM-DD
```

<!-- Record only what the skill's mechanics need. Inventory counts and
     top-level listings rot — discover them live instead. -->

## Host notes

<!-- per-PC volatile state, true only on the named host -->

## Rulings

<!-- user-signed rules: R1 (signed: YYYY-MM-DD, source: ...): ... -->

## Show notes

<!-- per-title quirks, keyed by title with (active|done) status -->

## Pending

<!-- drafts awaiting user signoff; never trusted, never executed -->

## Open

<!-- continuity: unfinished threads -->
