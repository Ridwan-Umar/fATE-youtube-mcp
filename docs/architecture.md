# Architecture overview

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 27 November 2026; updated 30 November 2026. Describes the code on this date;
  planned parts are marked.

## Layers

```text
MCP client (stdio)
   │  protocol messages on stdout; diagnostics on stderr
   ▼
server.py ── create_server(provider, registrars, resources)
   │  main() builds runtime.py (settings → auth, quota, cache, proposals, provider)
   │  resources.py: guide, quota status, skills, account-scoped proposals
   │  discovery/tools.py: get_video_summary, find_similar_videos, find_similar_channels
   │  personalisation/tools.py: recommend_videos, analyse_engagement
   │  playlists/tools.py: proposal, creation and recovery tools
   ▼
Feature modules — business logic, no Google calls
   discovery/        Ridwan   references, summaries, bounded retrieval/ranking, MCP tools
   personalisation/  Srijan   source collection, profiles, recommendations, saved-interest analysis
   playlists/        Aditya   constraints, selection preview, versioned proposals
                     proposals.py stores account-scoped snapshots in SQLite
   │  use only the provider interfaces they need
   ▼
providers/base.py ── PublicReader · PersonalReader · PlaylistWriter = YouTubeProvider
   ├─ common.py      input checks and coverage helpers shared by both providers
   ├─ fake.py        FakeReadProvider (reads), FakeProvider (reads + writes)
   ├─ youtube.py     YouTubeApiProvider over the official client (offline-tested only)
   └─ cached.py      CachedProvider: account-scoped cache around a provider
   ▲
infrastructure/ ── shared safeguards used by providers and workflows
   quota.py          QuotaLedger, QuotaReservation, QuotaStore, documented costs
   reliability.py    retry_safe_read
   auth.py           AuthManager, TokenStore: scopes, consent, refresh, revoke, delete
   cache.py          MetadataCache: account-scoped, retention, verified deletion
cli.py ── youtube-mcp-auth login | status | logout
scripts/ ── check_repository.py (secrets, skills, brain, ADRs) · local_check.py · fixture_server.py
```

`config.py` (shared limits), `models.py` (shared contracts) and `errors.py` (stable error
categories) are imported by every layer and import nothing from the others, except that
`models.py` uses `ErrorInfo` from `errors.py`.

## Rules that hold across layers

| Rule | Where it is enforced |
|---|---|
| Only the provider layer talks to YouTube | Feature modules receive a provider object; none imports a Google client |
| Missing values stay explicit (`None`, never 0 or a guess) | `models.py` validators, e.g. `duration_seconds > 0` |
| Personal reads require an authorised account and make no request otherwise | Provider access step, before input checks |
| Defined failures use one of the SRS 3.4 categories, with recovery text | `YouTubeMcpError` / `ErrorInfo` |
| A write workflow reserves its whole quota after confirmation and before its first write | `QuotaLedger.reserve`; refused plans make zero calls |
| Writes are never retried automatically; uncertain outcomes are reported | `PlaylistWriter` contract, `WriteResult` |
| Each playlist proposal is scoped to an account and exact version | `ProposalStore` transaction and expected-version checks |
| Shared limits come from one place | `config.py` |
| Tests and CI need no credentials | Fakes, scripted Google services and synthetic fixtures; `.github/workflows/ci.yml` |
| Tokens never reach the model or the repository | `AuthManager` is the only reader; `TokenStore` refuses Git working trees; CI secret scan |
| Disconnection deletes every local store, verified; failure blocks reuse | `Runtime.disconnect` purgers `cache` and `proposals`; `deletion_incomplete` state |
| Personal cache and proposal reads are account-scoped | Scope derived from `AccountContext`; active account from server settings |

## Ownership

Person 1 owns `server.py`, `runtime.py`, `resources.py`, `cli.py`, `config.py`, `models.py`,
`errors.py`, `providers/` and `infrastructure/`. Feature owners own their package, its tests and its documentation, and
decide which provider operations their workflows need.

Details: [setup](setup.md), [real provider](youtube-provider.md),
[auth and privacy](auth-and-privacy.md), [resources](resources.md),
[fake provider](fake-provider.md),
[provider writes and quota](provider-writes-and-quota.md),
[discovery scoring](discovery-scoring-contract.md), [personalisation](personalisation.md),
[playlists](playlists.md).

Design decisions: [ADR-001](adr/001-provider-boundary.md).

Session 14 connects the public discovery service to the runtime's shared unit/search
ledgers in `server.main`. It reserves the full plan before seed lookup and conservatively
charges method-level page bounds; the provider now caps sparse paged reads accordingly.
Shared signatures remain unchanged. [Workflow and limitations](video-discovery.md).

Session 16 adds a channel discovery service and adapter using the same provider and ledgers.
It reserves bounded channel/upload reads, compares descriptions and sampled video metadata,
and checks a request-local deadline. No shared model/provider signature changes.
[Channel workflow](channel-discovery.md) · [ADR-006](adr/006-channel-discovery.md).

## UML and ER diagrams (SE-2)

Added 2 December 2026. The diagrams are drawn from the code as it stands; GitHub renders
Mermaid.

### Provider interfaces (class diagram)

```mermaid
classDiagram
    class PublicReader {
        <<abstract>>
        get_videos(ids) Collected~Video~
        get_channels(ids) Collected~Channel~
        get_channel_by_handle(handle) Channel
        search_video_ids(query, max) Collected~str~
        search_channel_ids(query, max) Collected~str~
        list_upload_video_ids(playlist, max) Collected~str~
    }
    class PersonalReader {
        <<abstract>>
        get_own_channel(account) Channel
        list_liked_videos(account, max) Collected~Video~
        list_subscribed_channel_ids(account, max) Collected~str~
        list_playlists(account, max) Collected~PlaylistRef~
        list_playlist_items(account, playlist, max) Collected~PlaylistItem~
    }
    class PlaylistWriter {
        <<abstract>>
        create_playlist(account, title, description, privacy, reservation) WriteResult
        insert_playlist_item(account, playlist, video, position, reservation) WriteResult
    }
    class YouTubeProvider
    PublicReader <|-- YouTubeProvider
    PersonalReader <|-- YouTubeProvider
    PlaylistWriter <|-- YouTubeProvider
    YouTubeProvider <|-- YouTubeApiProvider
    YouTubeProvider <|-- CachedProvider
    YouTubeProvider <|-- FakeProvider
    CachedProvider o-- YouTubeProvider : wraps
    YouTubeApiProvider ..> QuotaReservation : charges writes
```

### Local storage (ER diagram)

Four SQLite files live in the data directory, outside any Git working tree. Tokens are
separate per-account files managed by `TokenStore`.

```mermaid
erDiagram
    playlist_proposals ||--|{ playlist_proposal_versions : "has versions"
    playlist_proposal_versions ||--o| playlist_creation_operations : "creation progress"
    playlist_proposals {
        TEXT proposal_id PK
        TEXT account_id
        INTEGER current_version
        TEXT state "ready | cancelled"
        TEXT created_at
        TEXT updated_at
    }
    playlist_proposal_versions {
        TEXT proposal_id PK,FK
        INTEGER version PK
        TEXT title
        TEXT description
        TEXT privacy "private | unlisted | public"
        TEXT selection_json
        TEXT created_at
    }
    playlist_creation_operations {
        TEXT proposal_id PK,FK
        INTEGER proposal_version PK,FK
        TEXT account_id
        TEXT payload_json "status, playlist_id, inserted ids, error"
        TEXT updated_at
    }
    metadata_cache {
        TEXT scope PK "public or account id"
        TEXT namespace PK
        TEXT key PK
        TEXT value_json
        REAL stored_at "purged after 24 h"
    }
    quota_spending {
        TEXT ledger PK "units or search"
        TEXT day PK "Pacific Time"
        INTEGER spent_units
    }
```

### Confirmed playlist creation (sequence diagram)

```mermaid
sequenceDiagram
    actor User
    participant Client as MCP client
    participant Tools as playlists/tools.py
    participant Service as PlaylistCreationService
    participant Ledger as QuotaLedger
    participant Provider as YouTubeProvider
    User->>Client: create the proposal
    Client->>Tools: create_playlist(proposal_id, expected_version)
    Tools->>Client: elicitation: account, title, privacy, items, constraints
    Client->>User: confirmation dialog
    User-->>Client: approve / decline / cancel
    Client-->>Tools: action
    alt not approved
        Tools-->>Client: not_confirmed (zero writes)
    else approved
        Tools->>Service: create(account, proposal, version)
        Service->>Service: write-scope preflight
        Service->>Ledger: reserve channel + recheck + create + N inserts
        Service->>Provider: get_own_channel (channel_required stops here)
        Service->>Provider: get_videos (recheck approved metadata)
        Service->>Provider: create_playlist
        loop each approved item, in order
            Service->>Provider: insert_playlist_item
        end
        Service-->>Tools: completed / partial / uncertain progress
        Tools-->>Client: link, counts, runtime, constraints
    end
```
