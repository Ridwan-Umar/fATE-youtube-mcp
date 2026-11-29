# MCP resources

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 29 November 2026
- **Status:** Registered by `youtube-mcp` and tested through an in-memory MCP client. The
  proposal URIs were accepted by Aditya in Session 13.

[resources.py](../src/youtube_mcp/resources.py) · tests: `tests/test_resources.py`

| URI | Content |
|---|---|
| `youtube://guide` | Plain-text usage guidance: metadata only, untrusted titles, coverage, confirmation, quota |
| `youtube://quota/status` | `{"units": QuotaStatus, "search_calls": QuotaStatus}` for the current Pacific Time day |
| `youtube://skills` | `{"skills": [{folder, name, description, path}]}` from `skills/*/SKILL.md` frontmatter |
| `youtube://proposals` | `{"proposals": [...]}`: current version of each proposal of the active account |
| `youtube://proposals/{proposal_id}` | One proposal's current version |

All resources return JSON except the guide. A defined failure is returned as
`{"error": {"category", "message", "recovery"}}`; the SDK would otherwise turn a raised
exception into an opaque message.

## Proposal resources

- The account comes from `Runtime.active_account()` (server setting `YOUTUBE_MCP_ACCOUNT`), and
  must be `authorised`. No URI parameter names an account.
- Another account's proposal and a missing one give the identical `unavailable_item` body.
- Each view adds `write_marker`, `provider_description` and `"confirmation": "not_recorded"`.
  Reading a resource never confirms, approves or schedules a write.
- Read-only: reading a resource never performs or approves a write. The playlist feature registers
  separate proposal and recovery tools when a provider is configured; its YouTube write tools are
  disabled by default.

Wiring, in `server.main`:

```python
register_proposal_resources(server, runtime.proposals, runtime.active_account)
```

`ProposalStore` is opened at `<data dir>/proposals.sqlite3`. A feature adapter that creates
proposals should use the same `runtime.proposals` instance.

## Still open

- No subscription or change notification for proposal resources.
- The skills listing is populated from `skills/*/SKILL.md`, including `video-to-playlist`.
