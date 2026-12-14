# Media layout contract

## Series

```text
Series folder/
└─ Season NN/
   ├─ <original video filename>
   └─ <original video basename>.nfo
```

- Preserve video filenames.
- Use zero-padded `Season NN`.
- Use `Season 00` for specials.
- Episode NFO basename must match the video basename.

## Movies

- Preserve the user's movie folder name.
- Preserve the movie filename.
- Do not generate `movie.nfo`.

## Subtitles (auxiliary)

Only produced by the standalone `task subtitles` commands; not part of the
standard pipeline.

- Input: `<staging>/subs/`.
- Output: beside the matched video.
- Preserve language and flags.
- Normalize known language tags; report unknown tags.

## Extras

- Keep artwork in the movie or series folder.
- Move all other non-main files to `EXTRA/`.
- Do not claim Jellyfin indexes `EXTRA/`.

## NFO minimum

```xml
<episodedetails>
  <title>Episode Title</title>
  <season>0</season>
  <episode>2</episode>
</episodedetails>
```
