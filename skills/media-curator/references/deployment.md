# Deployment contract

## Supported execution

- Local filesystem.
- SMB or network mount exposed as a normal filesystem path.
- Windows, macOS, or Linux agent hosts.

## Required paths

- qBit content path on the qBit host.
- Matching qBit path on the agent filesystem.
- Media staging root.
- Candidate root outside the active Jellyfin library.
- Jellyfin library root.
- Shared campaign root.

## Path mapping example

```json
{
  "qbit_content_path": "/downloads",
  "agent_content_path": "Z:/Downloads"
}
```

## Transfer rules

- qBit to media staging: `copy`.
- Organizer within media filesystem: `move`／rename.
- No hardlink.
- No copy checksum or size verification.
- Never delete the qBit source.
- Stop when rename fails.
