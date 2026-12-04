# Live OAuth evidence — 4 December 2026

- **Scope:** First live OAuth run. Consent for read-only access, then the personal tools
  (FR-3 `recommend_videos`, FR-4 `analyse_engagement`) through the real stdio server.
- **Evaluator:** Kkshiteej, with an AI coding assistant. Human review pending.
- **Environment:** Windows 11 (10.0.26300), Python 3.12, locked dependencies, branch
  `kkshiteej/cross-process-quota`.
- **Credentials:** Desktop OAuth client (Cloud project in Testing mode, owner's test user),
  stored outside the repository; API key from a git-ignored `.env`. Neither is recorded here.
- **Privacy:** this record holds counts and statuses only. No titles, video IDs, channel
  names or account identifiers are stored.

## Results

| Check | How | Result | Status |
|---|---|---|---|
| Consent (read-only) | `youtube-mcp-auth login main`, approved in the browser | `main: authorised`; `status` shows `[read]`; only `youtube.readonly` was requested | Pass |
| Disabled API in the client's project | first `local_check.py --only live-personal --live-account main` | `403 accessNotConfigured`, reported misleadingly as an item refusal; fixed as **D-07** | Defect found, fixed |
| FR-4 through MCP stdio | same command after enabling the API | `analyse_engagement` status `partial`: sources likes 48, playlists 11, subscriptions 50; 59 unique videos; all three sources truncated at the collection limits and disclosed | Pass |
| FR-3 through MCP stdio | same run | `recommend_videos` status `ranked`, topic chosen from the profile vocabulary, 5 recommendations | Pass |
| Process hygiene | local-check `live-personal` | server exited with code 0 after stdin closed | Pass |

### Refresh, revocation and disconnect (17:54–18:00 UTC)

| Check | How | Result | Status |
|---|---|---|---|
| Refresh without a browser | Stored access token expired at 17:54:40 UTC; `live-personal` re-run at 17:56:30 | PASS with the same counts; token expiry moved to 18:56:32 UTC; no browser opened | Pass |
| Disconnect with remote revocation | `youtube-mcp-auth logout denytest` (second local account on the same Google account) | `remote_revocation: revoked`; token, state, cache, proposals removed; `verified: true` | Pass |
| Revocation seen by another local account | `live-personal` for `main` after the revocation | **Defect D-08**: a crash ("Error executing tool"). Google revokes the whole grant, `main`'s locally valid access token was refused, and the mid-request `RefreshError` escaped. After the fix: `expired_access`, and `status` shows `main: revoked` | Defect found, fixed, re-run passes |
| Disconnect after revocation | `logout denytest2`, `logout main` | Both `verified: true`. Remote revocation reported `failed` (grant already revoked) and `no_token` (token already deleted when marked revoked) — accurate reports | Pass |
| Consent denial | four attempts, the last at 18:07 UTC after `logout main` revoked the grant | Each was approved in the browser, so **no live denial was recorded**. Denial handling remains covered offline (`test_denied_consent_is_recorded`, `test_unticked_scope_counts_as_denied`) | Not run live |

`partial` is the correct status here: the collector stopped at its documented per-source
limits and said so, rather than reporting a complete profile.

## Not verified yet

- A live denied consent (see above).
- `--write` consent, the channel preflight against this account, any playlist write, and a
  real MCP client's confirmation dialog.
