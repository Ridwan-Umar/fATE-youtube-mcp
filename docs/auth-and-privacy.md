# Authentication, token storage and local data

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 29 November 2026
- **Status:** Implemented with injected Google calls and tested offline. Read-only consent
  was run against Google on 4 December 2026
  ([live OAuth evidence](evidence/live-oauth-2026-12-04.md)); live refresh and revocation
  are recorded there when run.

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
| Last disconnection could not verify deletion | `revoked` (recorded as `deletion_incomplete`) | `authorisation_required`, telling the person to rerun `logout`; login is refused too |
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
3. Run each purger, named in the report:
   - `cache`: `MetadataCache.delete_account`, which re-counts the account scope.
   - `proposals`: `ProposalStore.delete_account`, which deletes the account's proposals,
     every proposal version and all creation progress in one transaction, then re-counts.
4. If anything failed, record `deletion_incomplete` for the account.

`DeletionReport.verified` is true only when nothing failed. A failed, unverifiable or
raising step is listed in `failed`, and the CLI exits non-zero. While `deletion_incomplete`
is recorded, the account reads as `revoked`, `credentials_for` refuses to return credentials,
and `login` is refused, so the account cannot be reused on top of residual data. Rerunning
`youtube-mcp-auth logout <account>` retries every purge. A verified retry removes the
marker, and the account can then be authorised again. Other accounts' data is untouched.

**Local deletion does not delete YouTube data (NFR-S3).** `logout` removes only what this
server stored on the computer. Playlists the server created, likes, subscriptions and
everything else in the YouTube account stay unchanged, and the CLI says so after every
logout. Remove the app's access at <https://myaccount.google.com/permissions>.

The YouTube developer policies require deletion within 7 days of a revocation made through
the client. This happens immediately. See [[oauth-scopes-and-revocation]] in the brain vault
([note](../brain/resources/oauth-scopes-and-revocation.md)). Tests:
`tests/infrastructure/test_disconnect.py`.
