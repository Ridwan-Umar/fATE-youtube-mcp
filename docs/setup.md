# Setup

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 29 November 2026
- **Status:** Offline steps checked on Windows 11 with uv 0.12.3. Sections 2–3 were run
  live on 4 December 2026 (API key, Desktop OAuth client, read-only consent); see the
  [live OAuth evidence](evidence/live-oauth-2026-12-04.md). The `--write` consent and the
  client step (section 4) have not been run yet.

## 1. Offline development (no Google account needed)

```text
uv sync --locked
uv run --locked pytest
uv run --locked python examples/fake_write_outcomes.py
uv run youtube-mcp          # starts over stdio; resources only, no provider
```

Every test and example uses fakes or scripted Google responses.

### One-command check

```text
uv run --locked python scripts/local_check.py --report local-check-report.md
```

This builds, lints, tests and validates the repository, and runs the examples. It also
starts the server over stdio, calls the read-only `get_video_summary` on fixture data and
stops the process. Every step is reported as PASS, FAIL or SKIPPED. See the
[local-check skill](../skills/local-check/SKILL.md). `scripts/check_repository.py` alone runs
the secret scan and the skill, brain-note and ADR checks; it needs only Python.

## 2. Public access (API key)

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project and enable
   **YouTube Data API v3**.
2. Create an **API key** and restrict it to the YouTube Data API.
3. Set `YOUTUBE_API_KEY` in the MCP client's server environment (see `.env.example`).

Quota belongs to the Cloud project: 10,000 units per day, plus a separate 100
`search.list` calls, reset at midnight Pacific Time. See
[provider writes and quota](provider-writes-and-quota.md#documented-costs).

## 3. Personal access (OAuth)

1. In the same project, configure the **OAuth consent screen** (External, Testing) and add
   the test users' Google accounts.
2. Create an **OAuth client ID** of type **Desktop app** and download its JSON. Store it
   outside the repository and set `YOUTUBE_MCP_CLIENT_SECRETS` to its path.
3. Authorise a local account name:

   ```text
   uv run youtube-mcp-auth login main           # likes, subscriptions, playlists (read-only)
   uv run youtube-mcp-auth login main --write   # also playlist creation
   uv run youtube-mcp-auth status
   ```

   A browser opens Google's consent screen; the redirect returns to a loopback port.
4. Check the personal tools end to end (counts only are reported):

   ```text
   uv run --locked python scripts/local_check.py --only live-personal --live-account main
   ```

5. Set `YOUTUBE_MCP_ACCOUNT=main` for the server. The server derives the active account from
   this setting; a client cannot choose another account.

To disconnect, revoke the token and delete all local data for the account:

```text
uv run youtube-mcp-auth logout main
```

It prints a deletion report (`token`, `state`, `cache`, `proposals`) and exits non-zero
unless deletion was verified. After an unverified deletion the account is blocked: run
`logout` again until it reports `"verified": true`. See [auth and privacy](auth-and-privacy.md).

## 4. Connect an MCP client

Register the stdio command with the client, for example:

```json
{
  "mcpServers": {
    "youtube": {
      "command": "uv",
      "args": ["--directory", "D:/path/to/fATE-youtube-mcp", "run", "youtube-mcp"],
      "env": {
        "YOUTUBE_API_KEY": "...",
        "YOUTUBE_MCP_CLIENT_SECRETS": "C:/Users/you/secrets/client.json",
        "YOUTUBE_MCP_ACCOUNT": "main",
        "YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES": "false"
      }
    }
  }
}
```

The server exposes core resources plus `get_video_summary`, `find_similar_videos` and
`find_similar_channels` when a provider is configured. It also registers account-bound playlist
proposal and recovery tools. The creation and resume tools require
`YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true`; keep it false until the selected client's human
approval UI is verified. No client UI or live playlist write has been verified.
[Channel workflow](channel-discovery.md), [playlist workflow](playlists.md#mcp-tools),
[resources](resources.md) and [video discovery](video-discovery.md) describe the interfaces.

## Where local data lives

`YOUTUBE_MCP_DATA_DIR`, default `%LOCALAPPDATA%\youtube-mcp` (Windows) or
`~/.local/share/youtube-mcp`:

| File | Contents |
|---|---|
| `tokens/<account>.token.json` | OAuth token (owner-only permissions where supported) |
| `tokens/<account>.state.json` | Recorded denial, revocation or incomplete deletion |
| `cache.sqlite3` | Account-scoped metadata cache, 24-hour retention |
| `quota.sqlite3` | Units and search calls spent per Pacific Time day |
| `proposals.sqlite3` | Aditya's playlist proposals, versions and creation progress |

Starting the server or the CLI refuses a data directory inside a Git working tree.

## Tested environment (SRS 2.4, Appendix C)

For submission, the TA-approved reference is Ridwan's Intel i7-13650HX **16 GB**
Windows 11 build 26200 machine with Python 3.12.16.
[Approval and benchmark acceptance](evidence/reference-hardware-approval.md).
The table below retains Kkshiteej's earlier live-test environment.

| Item | Tested |
|---|---|
| OS | Windows 11 Home 10.0.26300 (development laptop, 16 GB RAM, not the 8 GB reference) |
| Runtime | Python 3.12.13 through uv 0.12.3, `uv sync --locked` |
| Libraries | mcp 2.3.0, google-api-python-client 2.202.0, google-auth 2.63.1, google-auth-oauthlib 1.5.0, scikit-learn 1.9.1, pydantic 2.14.4 |
| Transport | Local stdio; `local-check` starts and stops the server |
| Live API | Public reads with an API key, 2 December 2026 ([evidence](evidence/live-public-2026-12-02.md)) |
| MCP client | **Not yet recorded.** Fill in the client name and version after the Stage 4 demonstration |
| Confirmation mechanism | MCP elicitation (form) of the exact proposal, issued by `create_playlist`; writes stay disabled until it is checked in that client |
| Enabled APIs and scopes | YouTube Data API v3; `youtube.readonly` for personal reads, `youtube` for playlist writes |
| Quota settings | 10,000 units per day with a separate search-call ledger; costs in `infrastructure/quota.py` |

