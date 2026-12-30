# Presentation contract

Fixed shapes for everything the agent shows the user. Any model renders the
same shape. Only the content varies. Structure is the contract. Language
follows the user.

## Rules

- Outcome language, never command names. "Staged 13.7 GB" not "ran task
  stage".
- Numbers carry units. Paths stay short but complete enough to audit.
- Close every question: evidence, then options, then a recommendation,
  then the default answer. Never an open question.
- Junk never surfaces. Junk, NCOP, menu, and CD classifications stay
  internal. Each release shows one junk count.
- Status names appear verbatim (`Downloaded`, `Done`, ...). They are short.
  No translation layer.

## Shape 1 — Observation report (every turn)

```
<one-line session state: runtime root OK, N releases in flight, M blocked>

| Release | State | Note |
|---|---|---|
| <name> | Downloaded | ready to process |
| <name> | Blocked | qBit reports missingFiles |

<at most one question, in Shape 3 format; may be the next-step approval; omit when none>
```

The `State` column shows the row's verbatim Notion status value. Evidence about
qBit (complete, missing, 2 candidates) goes in the per-row `Note` column, never
merged into `State`. A `blocked` note under a `Downloading` row is not a
contradiction — State is what Notion says, notes are what qBit says.

The single question MAY be the next-step approval ("start these N releases?")
with Options and Default, not only an exception item. Shape 3 stays for
per-item exceptions.

The "at most one question" limit applies after init, during observation and
processing. The Stage 0 CONTEXT interview (`init.md`) is its own batched form:
one numbered question list covering every top-level directory.

## Shape 2 — Batch plan (the one approval per batch)

Before any deploy. One table per release, then one exceptions table, then the
Not ready list.

```
Ready to place <N> releases:

| # | Release | → Row (match) | Episodes | Junk | Subs | New folder | Action |
|---|---|---|---|---|---|---|---|
| 1 | <torrent name> | <row title> | S2E01–24 | 6 files → EXTRA | ok | <show>/Season 02 (new) | deploy new |
| 2 | <torrent name> | <row title> | S0E01–03 | 2 files → EXTRA | 3 collisions | <show> (existing) | replace season 2 |

Exceptions (need your word):
| # | Item | Evidence | Options | Recommendation | Default |
|---|---|---|---|---|---|
| a | <SP01> | title card, 24 s, NCOP token | skip / S0 | skip | skip |

Not ready (<N>):
| Release | Reason |
|---|---|
| <torrent name> | blocked: torrent no longer in qBit |
| <torrent name> | mapping held: unmap

Rows to create: <none | name + Destination + year + TMDB id>
```

Keep the columns fixed. "Match" shows torrent → row so a wrong pair is
visible. `Subs` shows the subtitle flag or the collision count.
Not ready lists blocked rows and mapping-held rows with their reasons.
A release with no exception row has nothing to confirm beyond the table.

## Shape 3 — Exception question

```
<evidence: what was observed, with the strongest fact first>
Options: <a> / <b> / <c>
Recommendation: <one, with the reason in five words or fewer>
Default if you say nothing: <option>
```

## Shape 4 — Close-out (after deploy)

One line per release:

```
<name> → <destination> (<action>, <N> episodes, backup: <path|none>)
<name> → ignored (<reason>)
```

Plus one line for the batch: `<K> done, <M> blocked (reason), <J> skipped, <I> ignored`.
