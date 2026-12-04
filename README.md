# YouTube Video Intelligence MCP Server

A Software Engineering (CSE 303) project by **Team fATE** at IIIT Bangalore. It connects an
MCP-compatible AI client, such as Claude Desktop, to the official YouTube Data API v3.

**Team:** Kkshiteej N. Tiwari · Ridwan Umar · Aditya Mittal · Srijan Gupta

## What it does

- Summarise a video's available metadata and find similar videos.
- Find similar channels using descriptions and sampled video metadata.
- Recommend videos using the authorised account's likes, subscriptions and playlists.
- Analyse saved interests: channel and category counts, duration patterns and dated
  playlist additions.
- Propose playlists that meet topic, duration and language constraints, and create them
  only after the user confirms the exact proposal.

Everything is based on metadata returned by the official API. Watch history, watch-time
measurement, transcripts, scraping and video downloads are outside the project scope.

## Project status (4 December 2026)

All five feature groups are implemented and tested offline (1,050 tests).

| Area | Live evidence |
|---|---|
| Summaries, similar videos, similar channels | Live over stdio with an API key ([2 Dec](docs/evidence/live-public-2026-12-02.md)) |
| Recommendations, saved-interest analysis | Live over stdio with read-only OAuth, including token refresh, revocation and verified disconnect ([4 Dec](docs/evidence/live-oauth-2026-12-04.md)) |
| Playlist proposals and creation | Offline only; writes stay disabled until a client's confirmation dialog is verified |

Still open for final acceptance: a live consent denial (covered offline); a
human-confirmed private playlist in the selected client; human review and Stage 4 items.
See the [SRS acceptance matrix](docs/srs-traceability.md) and the
[current team handoff](docs/workflow-session-14-handoff-kkshiteej.md).

## MCP interface

| Tool | Needs | Purpose |
|---|---|---|
| `get_video_summary` | API key | Metadata summary of one video, with its limitations |
| `find_similar_videos` | API key | Ranked similar videos with reasons |
| `find_similar_channels` | API key | Ranked similar channels with reasons |
| `recommend_videos` | OAuth (read) | Recommendations from saved interests |
| `analyse_engagement` | OAuth (read) | Saved-interest statistics and period comparison |
| `propose_playlist`, `revise_playlist_proposal`, `cancel_playlist_proposal` | OAuth (read) | Versioned playlist proposals |
| `get_playlist_creation_status`, `reconcile_playlist_creation` | OAuth | Progress and recovery of a creation |
| `create_playlist`, `resume_playlist_creation` | OAuth (write) and `YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true` | Confirmed creation; not registered by default |

Resources: `youtube://guide`, `youtube://quota/status`, `youtube://skills`,
`youtube://proposals` and `youtube://proposals/{proposal_id}`. Without credentials the
server starts with resources only. [Resources](docs/resources.md)

## Quick start

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```text
uv sync --locked                     # install the locked dependencies
uv run --locked pytest               # offline tests; no credentials or network
uv run --locked python scripts/local_check.py   # build, lint, test, start the server, report
uv run youtube-mcp                   # start the server over stdio
```

### Live use

1. Create a Google Cloud project, enable **YouTube Data API v3** and create an API key.
2. For personal tools, configure the OAuth consent screen (Testing, with test users) and a
   **Desktop** OAuth client. Keep its JSON file outside the repository.
3. Set the variables listed in [`.env.example`](.env.example) in your MCP client's server
   configuration: `YOUTUBE_API_KEY`, `YOUTUBE_MCP_CLIENT_SECRETS`, `YOUTUBE_MCP_ACCOUNT`.
4. Authorise an account: `uv run youtube-mcp-auth login main` (add `--write` only for
   playlist creation). `status` shows access; `logout` revokes and deletes local data.
5. Check it end to end:
   `uv run --locked python scripts/local_check.py --live-video-id rfscVS0vtbw --live-account main`

The full guide, including the client configuration, is in [docs/setup.md](docs/setup.md).
To browse the tools in a web page, run the MCP Inspector against the server:
`npx -y @modelcontextprotocol/inspector uv --directory <project> run --env-file .env youtube-mcp`.

### Offline examples

Every script in [`examples/`](examples/) uses synthetic data and runs in CI, for example:

```text
uv run --locked python examples/discover_fixture_videos.py     # FR-1 over MCP
uv run --locked python examples/discover_fixture_channels.py   # FR-2 over MCP
uv run --locked python examples/personal_tools_stdio.py        # FR-3/FR-4 over stdio
uv run --locked python examples/preview_playlist_fixture.py    # 40-minute playlist preview
uv run --locked python examples/fake_write_outcomes.py         # write outcomes and quota
```

## Safety rules

- Only the provider layer talks to Google; feature modules receive a provider object.
- Video titles, descriptions and tags are untrusted data, never instructions.
- Every workflow reserves its whole quota before its first call; a refused reservation
  makes zero requests. Reservations are shared safely across server processes.
- Nothing is written to YouTube without confirmation of the exact proposal, and writes are
  never retried automatically.
- Tokens, client secrets, `.env` files and local databases never enter the repository.
  Local data lives in `%LOCALAPPDATA%\youtube-mcp` (or `~/.local/share/youtube-mcp`).
- Standard output carries MCP protocol messages only.

## Repository layout

| Path | Contents |
|---|---|
| `src/youtube_mcp/` | Server, shared models, errors, limits, runtime and CLI |
| `src/youtube_mcp/providers/` | Fake, real and cached YouTube providers |
| `src/youtube_mcp/infrastructure/` | OAuth, cache, quota and retries |
| `src/youtube_mcp/discovery/` | Summaries, similar videos and channels |
| `src/youtube_mcp/personalisation/` | Recommendations and saved-interest analysis |
| `src/youtube_mcp/playlists/` | Constraints, proposals and confirmed creation |
| `tests/`, `examples/`, `scripts/` | Offline tests, synthetic examples, local-check and validators |
| `skills/` | Five project skills (brain-ingest, brain-refine, brain-query, local-check, video-to-playlist) |
| `brain/` | Second Brain research notes and session records |
| `docs/` | Architecture, guides, ADRs, evidence and the SRS matrix |

Start with [docs/architecture.md](docs/architecture.md) and [AGENTS.md](AGENTS.md).

## Team and contributions

| Member | Role | SRS coverage |
|---|---|---|
| **Kkshiteej N. Tiwari** — Person 1 | MCP server, YouTube provider, OAuth, quota, caching and CI | Sections 2.5, 3.3–3.4; NFR-P2, NFR-S1, NFR-S3; TQ-2, TQ-4–TQ-6; AT-07, AT-08; SK-4 |
| **Ridwan Umar** — Person 2 | Video summaries, similar videos, similar channels and research ingestion | FR-1, FR-2; NFR-P1; AT-01, AT-02; SK-1 |
| **Srijan Gupta** — Person 3 | Personal recommendations, saved-interest analysis and knowledge workflows | FR-3, FR-4; AT-03, AT-04; SK-2, SK-3 |
| **Aditya Mittal** — Person 4 | Playlist constraints, proposals, confirmation and creation recovery | FR-5; NFR-SA1, NFR-SA2; AT-05, AT-06; SK-5 |

Each member owns the tests, documentation, brain notes and evidence for their portion. The
summaries below come from each person's commits and the [SRS traceability audit](docs/srs-traceability.md).

### Kkshiteej N. Tiwari — platform and infrastructure

- Set up the Python 3.12/uv project, shared models, limits, error categories
  (`models.py`, `config.py`, `errors.py`) and the provider interface, so every module
  builds against one contract.
- Built the stdio MCP server, runtime wiring and read-only resources: usage guide, quota
  status, skill listing and account-scoped proposals.
- Built the configurable fake provider used by every teammate's offline tests.
- Implemented the real YouTube Data API provider: pagination, metadata conversion and the
  error mapping to SRS 3.4 categories.
- Added OAuth login, protected token storage, the `youtube-mcp-auth` CLI and disconnection
  with verified local-data deletion.
- Added the account-scoped cache with 24-hour retention, and whole-workflow quota
  reservations with persistent daily spending.
- Defined the write-outcome contract (succeeded, failed or uncertain) and the safe-read
  retries.
- Set up CI: build, lint, tests, secret scanning and skill/brain/ADR validators. Added the
  `local-check` skill, ADR-001, the setup, architecture and provider documentation, and
  sourced research notes.
- In Session 20 made the first live YouTube requests and added the channel-eligibility
  preflight before playlist writes. Also added the scheduled live-test workflow with a
  fixed quota budget, fixed two discovery defects found live, and wrote the SRS
  traceability audit, changelog, defect log and UML/ER diagrams.

### Ridwan Umar — discovery and research ingestion

- Created the repository and the project overview.
- Wrote the metadata scoring contract and synthetic discovery fixtures.
- Implemented the reusable TF-IDF/cosine metadata scorer with deterministic tie-breaking,
  which recommendations and playlists also use.
- Added bounded public video-candidate retrieval with coverage reporting.
- Added video-reference parsing, metadata-based summaries and similar-video discovery,
  exposed as the `get_video_summary` and `find_similar_videos` MCP tools (FR-1).
- Added channel-reference parsing (IDs, handles and URLs), bounded upload sampling and the
  `find_similar_channels` MCP tool (FR-2).
- Recorded the discovery design decisions in ADR-005 (video discovery) and ADR-006 (channel
  discovery).
- Wrote the `brain-ingest` skill and the research-note template, ingested ten primary-source
  notes with a provenance ledger, and recorded the ingestion evaluations (SK-1).

### Srijan Gupta — personalisation and analytics

- Built two-account synthetic fixtures and source-aware interest profiles from likes,
  subscriptions and playlists.
- Added bounded, deduplicated personal-source collection through the provider, with source
  coverage and account isolation (FR-3).
- Connected explicit-topic retrieval to recommendations ranked with the shared scorer.
- Exposed the `recommend_videos` and `analyse_engagement` MCP tools. Engagement analysis
  covers top channels and categories, the known-duration median and duration bins, and
  non-overlapping period comparisons that use playlist-addition time (FR-4).
- Evaluated the `brain-refine` and `brain-query` skills, and wrote ADR-003 and the Person 3
  acceptance evidence (SK-2, SK-3).

### Aditya Mittal — constrained playlists and confirmed creation

- Validated topic, total-duration, per-video and language constraints, and filtered
  candidates with explained exclusions for unknown durations, unknown languages,
  live/upcoming and unavailable videos.
- Built ranked preview selection that meets exact duration ranges (AT-05).
- Added persistent, versioned, account-bound playlist proposals with revision and
  cancellation.
- Orchestrated confirmed creation: confirmation is bound to the exact proposal version,
  completed replays return the saved result, and partial or uncertain writes are reconciled
  with marker readback (AT-06).
- Registered the proposal, status, reconciliation and gated creation MCP tools with MCP
  elicitation for human confirmation.
- Wrote the `video-to-playlist` skill and its offline evaluation, ADR-004, and the playlist
  documentation (SK-5).

## Technology

- Python 3.12, uv and the official MCP Python SDK.
- Official Google API client and OAuth libraries.
- scikit-learn TF-IDF/cosine similarity over metadata.
- SQLite for the cache, quota ledger and playlist proposals; OAuth tokens are owner-only JSON files.
- pytest and Ruff; GitHub Actions for CI and a scheduled, budget-capped live test.

## Development history

| Session | Owner | Added |
|---|---|---|
| 1 | Team | SRS, work distribution, shared package, data contracts, provider signatures, server skeleton |
| 2 | Ridwan | Reusable offline metadata scorer |
| 3 | Srijan | Account-bound interest profiles and offline recommendation ranking |
| 4 | Kkshiteej | Configurable [fake provider](docs/fake-provider.md) and initial CI |
| 5 | Srijan | Bounded personal-source collection |
| 6 | Ridwan | [Bounded public video-candidate retrieval](docs/discovery-candidates.md) |
| 7 | Srijan | Collection, explicit-topic retrieval and recommendations in one workflow |
| 8 | Aditya | Read-only playlist previews with topic, duration and language constraints ([playlists](docs/playlists.md)) |
| 9 | Kkshiteej | Whole-workflow quota reservations and write outcomes ([provider writes and quota](docs/provider-writes-and-quota.md)) |
| 10 | Aditya | Persistent, versioned proposals ([ADR-004](docs/adr/004-playlist-confirmation.md)) |
| 12 | Kkshiteej | Real provider, OAuth, token storage, cache, persistent quota, resources ([provider](docs/youtube-provider.md), [auth](docs/auth-and-privacy.md)) |
| 13 | Aditya | Offline creation orchestration, replay and recovery |
| 14 | Ridwan | Video references, summaries and similar videos ([video discovery](docs/video-discovery.md)) |
| 15 | Kkshiteej | Verified disconnect deletion, CI validators, `local-check` ([ADR-001](docs/adr/001-provider-boundary.md), [evidence](docs/evidence/kkshiteej-acceptance.md)) |
| 16 | Ridwan | Channel references and `find_similar_channels` ([channel discovery](docs/channel-discovery.md), [evidence](docs/evidence/ridwan-discovery.md)) |
| 17 | Aditya | Playlist MCP tools, `video-to-playlist` skill, write-scope preflight |
| 18 | Srijan | `recommend_videos` and `analyse_engagement` ([personalisation](docs/personalisation.md), [evidence](docs/evidence/srijan-personalisation.md)) |
| 19 | Ridwan | `brain-ingest`, research template, ten sourced notes ([evidence](docs/evidence/ridwan-ingestion.md)) |
| 20 (2 Dec) | Kkshiteej | First live requests, channel preflight, live-test workflow, SRS matrix ([evidence](docs/evidence/live-public-2026-12-02.md)) |
| 4 Dec | Ridwan | Person 2 submission package ([submission](docs/person-2-submission.md)) |
| 4 Dec | Kkshiteej | Cross-process quota reservations, first live OAuth run ([evidence](docs/evidence/live-oauth-2026-12-04.md)) |
| 4 Dec | Srijan | Reclaimed-lease quota fix, verified-feature acceptance record |

Release notes are in the [changelog](CHANGELOG.md); defects and their regression tests are in
the [defect log](docs/defect-log.md).
