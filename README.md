# YouTube Video Intelligence MCP Server

A Software Engineering project by **Team fATE** to connect an MCP-compatible AI client to the official YouTube Data API v3.

## Project status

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

- Summarise a video's available metadata and find similar videos.
- Find similar channels using descriptions and sampled video metadata.
- Recommend videos using authorised likes, subscriptions and playlists.
- Analyse saved interests, including channel/category counts and duration patterns.
- Propose playlists that satisfy topic, duration and language constraints, then create them only after explicit user confirmation.

Summaries and recommendations will be based on available metadata. Watch history, watch-time measurement, scraping and video downloads are outside the project scope.

## Work distribution

| Member | Main responsibility |
|---|---|
| Kkshiteej — Person 1 | MCP server, YouTube provider, OAuth, quota, caching and CI |
| Ridwan — Person 2 | Video summaries, similar videos, similar channels and research ingestion |
| Srijan — Person 3 | Personal recommendations, saved-interest analysis and knowledge workflows |
| Aditya — Person 4 | Playlist constraints, proposals, confirmation and creation recovery |

Each member owns tests and documentation for their portion. The team will agree on shared interfaces and check compatibility throughout development.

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
