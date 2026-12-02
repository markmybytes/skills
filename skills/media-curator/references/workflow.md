# Workflow checklist

| Stage | Handler | Action | Notion status |
|---|---|---|---|
| Observe | Agent + CLI | `status`, `notion list`, `qbittorrent list`, `inventory` | current |
| Match | Agent + CLI + Notion MCP | `task bind`, export `.torrent`, attach file | Agent MCP sets `下載中` |
| Download | qBittorrent | Download and seed | `sync` applies `下載完成` |
| Stage | CLI | `task stage` copy qBit content to media staging | `sync` applies `待字幕` |
| Subtitles | User | Place files under staging or declare none | Agent MCP sets `待配對` |
| Mapping | Agent + User | Research and approve episode map | Agent MCP sets `整理中` |
| NFO | CLI | `task nfo` write episode NFOs | `整理中` |
| Organize | CLI | `task organize series\|movie` place files, advance campaign | `整理中` |
| Subtitle placement | CLI | `task subtitles series\|movie` place sidecars | `整理中` |
| Verify | CLI | `task verify series\|movie` check candidate, advance campaign | Agent MCP sets `驗證中` |
| Deploy | User + CLI | `task deploy new\|replace` publish candidate, advance campaign | `sync` applies `完成` |
| Done | Agent + CLI | Update `Context`, confirm sync clean | `完成` |
| TMM | User | Manual scrape | Optional |
| Jellyfin | Agent or User | Optional scan | Optional |

## Jump rules

- Start from any stage when requested.
- Infer readiness from qBit, Notion, campaign, and filesystem evidence.
- Stop when evidence is insufficient.
- Process multiple releases sequentially.
