# fATE Handoff — Shared Contracts

## Purpose and team members

This document hands over the Day 1 portion of Person 1's infrastructure work so that Person 2 can begin independent development.

| Role | Member | Work package |
|---|---|---|
| Handed over by | Kkshiteej — Person 1 | MCP server, provider and infrastructure |
| Handed over to | Ridwan — Person 2 | Video summaries and similarity discovery |

- **Date:** 24 November 2026
- **Requirements source:** YouTube Video Intelligence MCP Server SRS, version 1.0
- **Work allocation:** fATE Project Work Distribution, Day 1
- **Main SRS coverage:** Sections 3.3 and 3.4; SE-6; NFR-Q2
- **Contract status:** Proposed. The team has not yet confirmed these signatures.

Ridwan depends directly on Person 1's metadata/search provider. Srijan and Aditya also consume these contracts, and both need Ridwan's scoring interface.

## Completed work

| File | Contents |
|---|---|
| `pyproject.toml`, `uv.lock`, `.python-version` | Python 3.12 package, locked dependencies, pytest and Ruff configuration |
| `src/youtube_mcp/config.py` | Shared SRS limits, timeouts and course quota budget |
| `src/youtube_mcp/models.py` | Video, channel, account context, coverage, playlist references/items and collected results |
| `src/youtube_mcp/errors.py` | The eleven error categories in SRS 3.4, with message and recovery guidance |
| `src/youtube_mcp/providers/base.py` | Public-read, personal-read and playlist-write signatures |
| `src/youtube_mcp/server.py` | Server entry point over standard input/output and feature-adapter registration |
| `tests/` | Offline tests for the limits, models, errors, signatures and server |

The server starts but exposes no feature tools. No method in `providers/base.py` has an implementation yet.

## Setup and checks

```text
uv sync
uv run pytest
uv run ruff check
uv run ruff format --check
```

No API credentials are required.

| Check | Result on 24 November 2026 (Windows 11, Python 3.12) |
|---|---|
| Automated tests | 21 passed |
| Ruff lint and format | Pass |
| Package build | Pass |
| Live YouTube access | Not run; not implemented |
| Connection from a real MCP client application | Not run |

## Interfaces available to Ridwan

Discovery code should depend on `PublicReader` rather than the complete provider.

| Method | Returns | Intended use |
|---|---|---|
| `get_videos(video_ids)` | `Collected[Video]` | Seed and candidate metadata |
| `get_channels(channel_ids)` | `Collected[Channel]` | Seed and candidate channel metadata |
| `get_channel_by_handle(handle)` | `Channel` | Resolve `@handle` references for FR-2.1 |
| `search_video_ids(query, max_results)` | `Collected[str]` | Bounded video-candidate search |
| `search_channel_ids(query, max_results)` | `Collected[str]` | Bounded channel-candidate search |
| `list_upload_video_ids(uploads_playlist_id, max_results)` | `Collected[str]` | Channel sampling for FR-2.2 |

Rules that affect discovery:

1. **Calls are synchronous.** Feature functions and MCP tools should use ordinary `def`.
2. **Missing values are `None`.** An empty description or tag list was supplied but is empty. A known duration is always greater than zero.
3. **Search and upload methods return IDs only.** Fetch metadata through `get_videos` or `get_channels`.
4. **Unavailable requested IDs are listed in `unavailable_ids`.** They do not raise an error. An unresolved handle raises `UNAVAILABLE_ITEM`.
5. **Provider order is not a similarity score.**
6. **Failures raise `YouTubeMcpError`** with an `ErrorCategory`, message and recovery guidance.
7. **Titles, names and descriptions are untrusted data.**
8. **Shared objects are immutable and reject unknown fields.** Propose model changes before editing them.

Register tools by exposing a function from `src/youtube_mcp/discovery/tools.py` with this signature:

```python
def register(server: MCPServer, provider: YouTubeProvider) -> None: ...
```

The locked MCP SDK is version 2. Use `from mcp.server import MCPServer`; version 1 `FastMCP` examples do not apply.

Until the shared fake provider is available, use `unittest.mock.create_autospec(PublicReader, instance=True)` with returned `Video`, `Channel` and `Collected` objects. This checks method names and arguments but does not reproduce provider behaviour.

## Work Ridwan can continue

| Day | Ridwan's task | Can proceed now? |
|---|---|---|
| 1 | Scoring contract, video/channel fixtures and note format | Yes, using the shared models |
| 2 | Reference parsing and metadata summaries | Yes; parsing needs no provider, and summaries can use a mocked `PublicReader` |
| 2 | First `brain-ingest` version | Yes; independent of this work |
| 3 | Preprocessing and deterministic scoring | Yes; scoring makes no provider calls |
| 4 | Similar-video retrieval, filtering and ranking | Needs the shared fake provider |
| 5 | Channel sampling and ranking | Needs the shared fake provider |

Suggested first steps:

1. Review `models.py` and `providers/base.py` against FR-1 and FR-2, then confirm or request changes.
2. Agree the scoring contract with Srijan and Aditya.
3. Implement `discovery/references.py`; reject malformed input with `INVALID_INPUT` before provider access.
4. Add scikit-learn with `uv add scikit-learn` and notify the team that `pyproject.toml` and `uv.lock` have changed.

Work mainly inside `src/youtube_mcp/discovery/` and `tests/discovery/`. Coordinate before editing shared files.

## Points requiring agreement

| Point | Members |
|---|---|
| Confirm Python 3.12, synchronous calls and the signatures above | All |
| Are separate video and channel searches both needed for candidate retrieval? | Ridwan |
| Are channel statistics or further metadata fields needed? They are not in the current contract. | Ridwan |
| `category_id` was added to `Video` because FR-4.1 ranks categories. Confirm whether category names are also needed. | Srijan |
| How are uncertain writes, timeouts and provider outages reported? SRS 3.4 names no category for them. | Aditya and all |
| Quota-reservation signatures have not been defined. | Aditya |

## Remaining Person 1 work

- **Next:** Configurable fake provider, stable error behaviour and initial CI.
- **Later:** Public reads and pagination; OAuth and personal sources; quota, caching and retries; write primitives and deletion; resources, `local-check` and remaining documentation.

The fake provider will be the next item delivered to unblock Ridwan's Day 4 work.
