# ADR-001: Provider boundary, runtime wiring and infrastructure ownership

- **Status:** Accepted; implemented and offline-tested. Live Google behaviour unverified.
- **Date:** 29 November 2026 (records decisions taken from Day 1 onwards)
- **Owner:** Kkshiteej, Person 1 (with AI assistance; human review pending)
- **Requirements:** AT-07, AT-08, AT-09 (infrastructure part), SK-4
- **Research:** [MCP stdio and the provider boundary](../../brain/resources/mcp-stdio-provider-boundary.md),
  [OAuth scopes and revocation](../../brain/resources/oauth-scopes-and-revocation.md),
  [quota and cache policy](../../brain/resources/youtube-quota-and-cache-policy.md)

## Context

Four people build features in parallel against one YouTube account and one daily quota.
Features need YouTube data, but if each one called Google itself, authentication, quota,
caching, error shapes and fixtures would drift apart. CI and routine development must run
without credentials. The MCP stdio transport reserves standard output for protocol messages.

## Decisions

1. **One provider interface.** `providers/base.py` defines `PublicReader`, `PersonalReader`
   and `PlaylistWriter`, combined as `YouTubeProvider`. Only `providers/youtube.py` imports
   the Google client. Feature modules receive a provider object and never construct one.
2. **One fake with the same contract.** `providers/fake.py` implements the same interface,
   including missing values, unavailable items, access failures and write faults. Teammates
   use it instead of private mocks, so a test double cannot silently disagree.
3. **Infrastructure owns mechanics, features own policy.** Person 1 implements how calls are
   made: OAuth, token storage, caching, quota ledgers, safe-read retries and write
   primitives. Feature owners decide which calls a workflow needs, and own ranking,
   recommendation, analysis, playlist selection and confirmation policy.
4. **Server registers, never embeds.** `create_server(provider, registrars, resources)`
   takes one registrar per feature `tools.py`. `server.main` builds a `Runtime` from the
   environment and registers only adapters whose prerequisites exist. Without credentials,
   it registers resources only.
5. **Stable errors.** Every defined failure is a `YouTubeMcpError` with an SRS 3.4
   category and recovery text. Tool and resource adapters return it as JSON with no token
   content.
6. **Account context is server-side.** The active account comes from `YOUTUBE_MCP_ACCOUNT`.
   Clients cannot name another account. Cache and proposal scopes derive from
   `AccountContext`.
7. **Disconnection is verified deletion.** `Runtime.disconnect` revokes remotely, then
   purges tokens, cache, proposals with their versions, and creation progress. Each purge
   reports separately. An unverified purge marks the account `deletion_incomplete`, which
   blocks reuse until a retried disconnection verifies deletion.
8. **Whole-workflow quota.** Workflows reserve their entire plan before the first call;
   refused plans make zero calls. Writes are never retried automatically.
9. **Protocol-clean stdout.** Diagnostics go to standard error. `local-check` fails if
   anything non-protocol appears on standard output.

## Consequences

- Feature tests run offline on the shared fake; CI needs no secrets.
- Changes to `models.py`, `providers/base.py`, `errors.py` or `config.py` affect every
  teammate and must be proposed to Person 1 first.
- Quota reservation is atomic within one process only; see the quota research note. Run one
  server per data directory.
- The trusted write-confirmation path depends on the chosen MCP client and is not verified.
  `create_playlist` stays unregistered (see [ADR-004](004-playlist-confirmation.md)).

## Alternatives considered

- *Each feature calls Google directly*: rejected. It duplicates OAuth and quota handling
  and makes CI require credentials.
- *Per-feature mocks*: rejected. Mocks drift from the real contract and hide integration
  failures, which the work distribution names as the main risk.
- *Soft-delete on disconnect*: rejected. Disconnection must remove data, and the policy
  requires deletion within 7 days of revocation.
