# Workflow checklist

| Stage | Handler | Action | Notion status |
|---|---|---|---|
| Match | Agent + CLI + Notion MCP | Match qBit torrent, export `.torrent`, attach file | `下載中` |
| Download | qBittorrent | Download and seed | `下載中` |
| Stage | CLI | Copy qBit content to media staging | `下載完成` → `待字幕` |
| Subtitles | User | Place files in `<staging>/subs/` or declare none | `待配對` |
| Mapping | Agent + User | Research and approve episode map | `整理中` |
| NFO | CLI | Write episode NFOs | `整理中` |
| Organize | CLI | Rename/move into candidate | `整理中` |
| Subtitle placement | CLI | Place sidecars | `整理中` |
| Verify | CLI | Verify video paths and NFOs | `驗證中` |
| Replace | Agent + User + CLI | Inherit, backup, swap | `驗證中` |
| Done | Agent + Notion MCP | Update Context and status | `完成` |
| TMM | User | Manual scrape | Optional |
| Jellyfin | Agent or User | Optional scan | Optional |

## Jump rules

- Start from any stage when requested.
- Infer readiness from qBit, Notion, campaign, and filesystem evidence.
- Stop when evidence is insufficient.
- Process multiple releases sequentially.
