# Path contract

This file is the single source of truth for path vocabulary. Other documents
link here instead of redefining the names.

| Term | Meaning |
|---|---|
| `job_root` | The media root that holds `.media-curator/jobs/<job_id>/job.json`. The job file is `<job_root>/.media-curator/jobs/<job_id>/job.json`. |
| `staging_root` | Media-side staging root. Per-release subpaths live under it, for example `<staging_root>/<release>/`. |
| `library_root` | Destination library parent. |
| `source_path` | Release path the CLI can open on the current agent host, local or SMB mount. `task bind --source-path` records it and `task stage --source-path` uses it. |
| `organize_output_root` | Parent where series organize output is written. The series directory is created under it. |
| `candidate_root` | Actual item directory after organize: `<organize_output_root>/<series dir>` for series, or `<movie library parent>/<movie folder>` for movies. Deploy consumes this path. |
| `destination_root` | New library path for `task deploy new`; it must not exist yet. |
| `target_root` | Existing library path for `task deploy replace`. |

## Composition

```text
job_root           <media root>
job.json           <job_root>/.media-curator/jobs/<job_id>/job.json

staging_root       Z:/media/staging
source_path        Z:/Downloads/<release>         # opened by the CLI on this host

series candidate   <organize_output_root>/<series dir>
movie candidate    <movie library parent>/<movie folder>
deploy new         candidate_root -> destination_root
deploy replace     candidate_root -> target_root
```

A wrong `job_root` is an error, not an empty success: the job must resolve at
`<job_root>/.media-curator/jobs/<job_id>/job.json`.

For movies, `task organize movie`, `task subtitles movie`, and
`task verify movie` take the movie library parent as their positional path and
build the item path with `--folder-name`. The resulting `candidate_root` is
`<parent>/<movie folder>`.

## Not filesystem paths

- `status --source` selects which sources to query: `all`, `notion`,
  `qbittorrent`, or `job`. It is a source selector, not a path.
- `--scope` selects replacement scope: `season` or `series`.
- `--transfer` selects the organize transfer: `move` (default) or `copy`.
- `--season` is a season number, not a path.

qBittorrent reports its own view of a release as `qbit_content_path` in the
WebAPI response. That value is live qBit evidence: it is not a job field, not a
config path, and it is never persisted. Map it to `source_path` before any file
operation:

```text
qbit view:      /downloads/Show [Group]/
CLI/SMB view:   Z:/Downloads/Show [Group]/
--source-path   Z:/Downloads/Show [Group]/
```

The two views may be the same string when both hosts share one path, but neither
implies the other. Only `source_path` reaches file operations.
