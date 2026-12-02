# Jellyfin naming reference

## Series

```text
Series (Year) [tmdbid-N]/
```

If no TMDB ID is available, omit the bracket suffix. If no year is available,
omit the parentheses.

## Seasons

```text
Season 00/
Season 01/
Season 02/
```

Specials use `Season 00`.

## Episode NFO

Place the NFO next to the video with the same basename:

```text
<video basename>.nfo
```

Minimum elements:

```xml
<episodedetails>
  <title>Episode Title</title>
  <season>0</season>
  <episode>2</episode>
</episodedetails>
```

`title` is mandatory. XML special characters must be escaped.

## Subtitles

Use the video basename plus language and extension:

```text
<video basename>.<lang>.<ext>
```

Do not delete unpaired or unmapped subtitles automatically.

## Extras

Prefer Jellyfin-recognized directories such as `extras/` or `featurettes/`.
Do not use `EXTRA/`.

## Final naming

The bundled organizer preserves source filenames. tinyMediaManager performs the
final `SxxExx` rename after `readNfo` restores the explicit mapping.
