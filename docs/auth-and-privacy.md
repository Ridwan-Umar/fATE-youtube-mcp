# Authentication, token storage and local data

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 29 November 2026
- **Status:** Implemented with injected Google calls and tested offline. The consent flow,
  refresh and revocation have **not** been run against Google.

[infrastructure/auth.py](../src/youtube_mcp/infrastructure/auth.py) ·
[infrastructure/cache.py](../src/youtube_mcp/infrastructure/cache.py) ·
[cli.py](../src/youtube_mcp/cli.py) · tests: `tests/infrastructure/test_auth.py`,
`tests/infrastructure/test_cache_and_quota_store.py`, `tests/test_runtime.py`

## Scopes

| Access | Scope requested | Why |
|---|---|---|
| Public reads | none (API key) | Public metadata needs no user consent |
| Personal reads | `youtube.readonly` | Likes, subscriptions and playlists |
| Playlist writes | `youtube` | `playlists.insert` and `playlistItems.insert` accept `youtube`, `youtube.force-ssl` or `youtubepartner`, not `youtube.readonly` |

Google does not support incremental authorisation for installed apps, so `login --write`
runs consent again with the write scope, which also covers reads.
Sources: [playlists.insert](https://developers.google.com/youtube/v3/docs/playlists/insert),
[playlistItems.insert](https://developers.google.com/youtube/v3/docs/playlistItems/insert),
[installed apps](https://developers.google.com/youtube/v3/guides/auth/installed-apps).

## Account state

`AuthManager.account_context(id)` returns the opaque `AccountContext` and makes no network
request:

| Situation | `access_state` | Provider error |
|---|---|---|
| No token | `authorisation_required` | `authorisation_required` |
| Consent declined, or the scope unticked | `denied` (recorded) | `authorisation_required` |
| Token without refresh token and expired | `expired` | `expired_access` |
| Refresh rejected with `invalid_grant` | `revoked` (recorded, token deleted) | `expired_access` |
| Usable or refreshable token | `authorised` | — |
| Authorised but scope too narrow | `authorised` | `insufficient_scope` |

A temporary refresh failure keeps the token and raises `rate_limited`. Error messages never
contain token content (tested with sentinel values).

## Token storage

- One `tokens/<account>.token.json` per account in `YOUTUBE_MCP_DATA_DIR`, written atomically,
  mode `0600` and directory `0700` where the OS supports it (Windows ignores POSIX modes;
  the per-user `%LOCALAPPDATA%` default relies on the user profile's ACLs).
- `TokenStore` and `build_runtime` refuse a directory inside a Git working tree.
- Account IDs are local names restricted to `[A-Za-z0-9][A-Za-z0-9_-]{0,63}`, so they cannot
  traverse paths.
- The server's active account comes from `YOUTUBE_MCP_ACCOUNT`. No tool or resource argument
  selects an account.

## Cache and retention

`MetadataCache` (SQLite) keys every entry by `(scope, namespace, key)`; the scope is `public`
or `account:<id>` and is derived from the `AccountContext`, so one account's lookup cannot
return another's entry. Entries at or past `CACHE_RETENTION_SECONDS` (24 h, a placeholder until
checked against the SRS) are never returned, are deleted when found, and are purged at
startup.

## Disconnection and verified deletion

`youtube-mcp-auth logout <account>` → `Runtime.disconnect` → `AuthManager.disconnect`:

1. Revoke the refresh token at `https://oauth2.googleapis.com/revoke` (skippable with
   `--keep-remote`). The report says `revoked`, `failed`, `no_token` or `not_requested`.
2. Delete the token and state files, then check that they no longer exist.
3. Run each purger (today: `MetadataCache.delete_account`, which re-counts the scope).

`DeletionReport.verified` is true only when nothing failed. A failed or unverifiable step is
listed in `failed`, and the CLI exits non-zero. Proposal deletion is **not** included yet:
`ProposalStore` has no delete method (Aditya's decision; see the handoff).
