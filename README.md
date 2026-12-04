# YouTube Video Intelligence MCP Server

A Software Engineering (CSE 303) project by **Team fATE** at IIIT Bangalore to connect an MCP-compatible AI client to the official YouTube Data API v3.

**Team:** Kkshiteej N. Tiwari · Ridwan Umar · Aditya Mittal · Srijan Gupta

## Project status

All five feature groups are implemented. Live stdio runs cover public discovery,
personal recommendations and saved-interest analysis. Playlist creation and recovery
have fixture coverage. Final acceptance still requires a human-confirmed private
playlist in the selected client, the remaining OAuth checks and team sign-off.
[SRS acceptance matrix](docs/srs-traceability.md)

For the 4 December submission, [Ridwan's Person 2 package](docs/person-2-submission.md)
contains the complete deliverable checklist, discovery review, demo commands and
performance evidence. The [current handoff](docs/workflow-session-14-handoff-kkshiteej.md)
lists the remaining team acceptance gates. Earlier session entries below are historical.

The Software Requirements Specification (SRS) and initial work distribution have been prepared. The shared Python package, data contracts, provider signatures and an MCP server skeleton are available. Ridwan's Session 2 adds a reusable offline metadata scorer. Srijan's Session 3 adds account-bound interest profiles and offline recommendation ranking with two-account fixtures. Kkshiteej's Session 4 adds a configurable [fake provider](docs/fake-provider.md) for offline reads and initial CI. Srijan's Session 5 adds bounded personal-source collection through those read interfaces. Ridwan's Session 6 adds [bounded public video-candidate retrieval](docs/discovery-candidates.md). Srijan's Session 7 connects collection, explicit-topic retrieval and recommendations in one offline workflow.

Aditya's Session 8 adds read-only playlist previews from supplied videos, with topic, duration and spoken-language constraints. Run `uv run --locked python examples/preview_playlist_fixture.py` for the 40-minute fixture. [Playlist selection](docs/playlists.md)

Kkshiteej's Session 9 adds whole-workflow quota reservations, an offline write-outcome contract and a `FakeProvider` that writes. Run `uv run --locked python examples/fake_write_outcomes.py` to see each outcome and a refused reservation. [Provider writes and quota](docs/provider-writes-and-quota.md)

Aditya's Session 10 adds persistent, account-scoped, versioned proposals and records the write and confirmation decisions. Run `uv run --locked pytest tests/playlists/test_proposals.py` for proposal lifecycle checks. [Proposal guide](docs/playlists.md) and [ADR-004](docs/adr/004-playlist-confirmation.md)

Kkshiteej's Session 12 adds the real YouTube provider, OAuth and protected token storage, an account-scoped cache with verified deletion, persistent daily quota with documented costs, and read-only MCP resources, including Aditya's account-scoped proposals. Playlist reads now return the exact description, so proposal markers can settle uncertain creation. All of it is tested offline; no live Google request has been made yet. [Setup](docs/setup.md) · [Real provider](docs/youtube-provider.md) · [Auth and privacy](docs/auth-and-privacy.md) · [Resources](docs/resources.md)

Aditya's Session 13 adds offline playlist creation orchestration, durable replay and conservative recovery. The MCP write tool remains disabled until a real client confirmation flow is verified. [Playlist guide](docs/playlists.md) · [Current team handoff](docs/workflow-session-14-handoff-kkshiteej.md)

Ridwan's Session 14 adds video-reference parsing, metadata summaries and the complete similar-video workflow. With a configured provider, the server exposes the read-only `get_video_summary` and `find_similar_videos` tools. Both reserve their read budgets before calls. Run `uv run --locked python examples/discover_fixture_videos.py` for offline MCP calls. [Video discovery](docs/video-discovery.md)

Kkshiteej's Session 15 completes the Person 1 infrastructure items from the Session 14 handoff. Disconnection now deletes playlist proposals and creation progress, and a failed deletion blocks the account until a retry verifies deletion. CI adds secret scanning plus skill, brain-note and ADR validation, and starts the server over stdio. The `local-check` skill runs everything in one command: `uv run --locked python scripts/local_check.py`. Live OAuth, live YouTube calls and real-client playlist confirmation remain unverified. [ADR-001](docs/adr/001-provider-boundary.md) · [local-check](skills/local-check/SKILL.md) · [Person 1 evidence](docs/evidence/kkshiteej-acceptance.md)

## Features

Ridwan's Session 16 adds supported channel IDs/handles/URLs, bounded upload sampling and
the read-only `find_similar_channels` MCP tool. A configured server now exposes all three
discovery tools. Run `uv run --locked python examples/discover_fixture_channels.py` for a
synthetic MCP example. [Channel discovery](docs/channel-discovery.md) ·
[Person 2 evidence](docs/evidence/ridwan-discovery.md)

Aditya's Session 17 connects playlist proposals and recovery to MCP, adds the
`video-to-playlist` skill, and preflights OAuth write scope before creation calls. Write tools
remain disabled by default until a real client demonstrates human confirmation. See
[playlist tools and evaluation](docs/playlists.md#mcp-tools) and the
[current team handoff](docs/workflow-session-14-handoff-kkshiteej.md).

Srijan's Session 18 adds two read-only MCP tools. `recommend_videos` uses an explicit topic
or selects a broad label from saved interests. `analyse_engagement` reports unique saved
videos, durations and dated playlist additions. Try both over stdio with synthetic data
using `uv run --locked python examples/personal_tools_stdio.py`.
[Personal tool guide](docs/personalisation.md) · [Person 3 evidence](docs/evidence/srijan-personalisation.md)

Ridwan's Session 19 completes [brain-ingest](skills/brain-ingest/SKILL.md), the
[research-note template](brain/templates/research-note.md) and ten newly ingested
primary-source notes. The [ingestion evidence](docs/evidence/ridwan-ingestion.md)
records source mappings, duplicate/failure evaluations and remaining acceptance.
All five skill definitions now pass strict repository validation. Continue from
the single [current team handoff](docs/workflow-session-14-handoff-kkshiteej.md).

Session 20 (2 December 2026) makes the project's first **live** YouTube requests. These are
public reads with an API key: summaries, similar videos and similar channels, called through
the stdio server. It adds the channel-eligibility preflight, so an account without a YouTube
channel can never reach a playlist write. It also adds a scheduled
[live-test workflow](.github/workflows/live.yml) with a fixed quota budget (TQ-5) and an
[SRS traceability matrix](docs/srs-traceability.md). The live run found two discovery
defects that the fixtures had missed, and both are fixed. See the
[live evidence](docs/evidence/live-public-2026-12-02.md).

Kkshiteej's 4 December session lets several server processes share one quota budget safely
and makes the first **live OAuth** run: read-only consent, then `analyse_engagement` and
`recommend_videos` against a real account over stdio. `local_check.py --live-account <name>`
repeats it and reports counts only. [Live OAuth evidence](docs/evidence/live-oauth-2026-12-04.md)

- Summarise a video's available metadata and find similar videos.
- Find similar channels using descriptions and sampled video metadata.
- Recommend videos using authorised likes, subscriptions and playlists.
- Analyse saved interests, including channel/category counts and duration patterns.
- Propose playlists that satisfy topic, duration and language constraints, then create them only after explicit user confirmation.

Summaries and recommendations will be based on available metadata. Watch history, watch-time measurement, scraping and video downloads are outside the project scope.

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

## Planned technology

- Python and the official MCP Python SDK.
- Official Google API client and OAuth libraries for YouTube access.
- scikit-learn for metadata similarity.
- pytest for offline tests and Ruff for linting/formatting.
- Local SQLite storage where persistence is required.

Run the offline scoring example with `uv run python examples/score_fixture_videos.py`. Run `uv run python examples/recommend_fixture_videos.py` for the offline two-account recommendation workflow. Run `uv run python examples/score_fake_provider_videos.py` for bounded retrieval with exclusions, coverage and real scoring. All examples use synthetic metadata without API credentials. See [personalisation](docs/personalisation.md) for its rules and remaining scope.

The project uses Python 3.12 and uv, with dependency versions recorded in `uv.lock`. Run `uv sync` to install and `uv run pytest` to test. With a provider configured, the server exposes public discovery and playlist proposal/recovery tools; playlist creation tools require `YOUTUBE_MCP_ENABLE_PLAYLIST_WRITES=true` and a verified approval client. Without credentials it exposes resources only. `uv run youtube-mcp-auth` authorises accounts; see [setup](docs/setup.md).

## Initial development steps

1. Agree on the Python version, shared data models and provider interfaces.
2. Establish the package structure and a fake provider for independent development.
3. Add small, tested increments for each feature.

Credentials, OAuth tokens and real private account data must stay outside the repository. Automated tests will use synthetic fixtures rather than live YouTube requests.

Run `uv run python examples/recommend_topic_fixture.py` for the complete offline explicit-topic recommendation example.
