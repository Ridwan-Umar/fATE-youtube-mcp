---
title: OAuth for a desktop MCP server - scopes, expiry and revocation
author: Kkshiteej (with AI assistance)
date: 2026-11-29
type: research
source:
  - https://developers.google.com/identity/protocols/oauth2/native-app
  - https://developers.google.com/identity/protocols/oauth2
  - https://developers.google.com/identity/protocols/oauth2/scopes
  - https://developers.google.com/youtube/terms/developer-policies
related_requirements: [AT-08, AT-09]
---

# OAuth for a desktop MCP server - scopes, expiry and revocation

**Flow.** For desktop apps Google recommends the loopback redirect
(`http://127.0.0.1:port`); custom URI schemes are "no longer supported" and out-of-band
copy/paste is deprecated. It says to "Always use PKCE". `InstalledAppFlow.run_local_server`
in `infrastructure/auth.py` uses this flow.
[Native apps](https://developers.google.com/identity/protocols/oauth2/native-app)

**Scopes.** The same page notes "Incremental authorization is not supported for installed
apps". So the project asks for `youtube.readonly` for personal reads and re-runs consent with
`youtube` when the person opts into playlist writes. The scope descriptions on Google's
[scope list](https://developers.google.com/identity/protocols/oauth2/scopes) were read
through a summary, not verbatim. The write-scope set in `auth.py` should be rechecked
against the `playlists.insert` reference before the live demo.

**Expiry.** Code must "anticipate the possibility that a granted refresh token might no
longer work". Listed causes include user revocation, six months unused, and the limit of
100 refresh tokens per account per client. They also include this: a "Testing" project
with an external user type "is issued a refresh token expiring in 7 days".
[OAuth 2.0 overview](https://developers.google.com/identity/protocols/oauth2)
The course project runs in Testing, so a weekly re-login is expected. `invalid_grant` on
refresh marks the account revoked and maps to `expired_access` with a re-login instruction.

**Revocation and deletion.** Revocation is a POST to `https://oauth2.googleapis.com/revoke`
with the token; revoking an access token also revokes its refresh token. The YouTube
developer policies say a client must "programmatically revoke that token right away". After
revocation through the client, deletion "must take place within 7 calendar days". After
revocation through Google's security page, deletion must happen within 30 days.
[Developer policies](https://developers.google.com/youtube/terms/developer-policies)

## Project decisions

- `youtube-mcp-auth logout` revokes remotely, then deletes the token, cached metadata,
  playlist proposals and creation progress immediately, verifying each.
- If any deletion is unverified, the account is marked `deletion_incomplete`. It reads as
  revoked, yields no credentials and cannot log in again until a retried logout verifies
  deletion. A failed deletion is never reported as success.
- Tokens stay in an owner-only directory outside any Git working tree; model-visible data
  carries only an opaque account ID and access state.

Not yet verified live: the consent screen, a real refresh and a real revocation call.
Related: [[mcp-stdio-provider-boundary]], [[youtube-quota-and-cache-policy]].
