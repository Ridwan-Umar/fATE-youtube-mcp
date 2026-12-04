# Video summaries and similar-video discovery

Ridwan — Person 2, Session 14, 29 November 2026. Implemented with AI assistance;
public live verification is recorded in the [2 December evidence](evidence/live-public-2026-12-02.md). Final human/client/reference-hardware acceptance is tracked in [Person 2 submission](person-2-submission.md).

## Entry points

`VideoDiscoveryService(provider, ledger, search_ledger)` in
[videos.py](../src/youtube_mcp/discovery/videos.py) exposes:

- `get_video_summary(reference) -> VideoSummary`
- `find_similar_videos(reference, *, limit=20, max_candidates=100) -> SimilarVideos`

The runtime registers MCP tools with the same names when a provider is configured.
Without credentials it continues to expose resources only. Both tools are read-only;
neither takes an account identifier, reads personal collections or performs writes.
They use the runtime's existing shared unit and search ledgers.

```json
{"name":"get_video_summary","arguments":{"reference":"<video ID or YouTube URL>"}}
```

```json
{"name":"find_similar_videos","arguments":{"reference":"<video ID or YouTube URL>","limit":10,"max_candidates":50}}
```

## Reference and summary rules

The parser accepts 11-character IDs using ASCII letters, digits, underscore and hyphen.
Supported URLs use HTTP or HTTPS and these explicit hosts: `youtube.com`,
`www.youtube.com`, `m.youtube.com`, `music.youtube.com`, and `youtu.be`.
Watch URLs require exactly one `v` parameter; short links require one path segment.
YouTube `/shorts/ID`, `/live/ID` and `/embed/ID` are also accepted. Tracking/time parameters
and fragments do not change the ID. Credentials, ports, lookalike hosts, ambiguous IDs,
unsupported paths and scheme-less URLs are rejected locally. No URL is fetched or followed.
These are application input conventions, not a claim to support every YouTube URL variant.

The summary is extractive: labelled uploader title plus up to 500 normalized description
characters. It marks truncation and returns the original typed video metadata, canonical
link, missing fields, coverage and explicit limitations. No transcript, video watching,
fact checking, translation or LLM generation occurs. Tags remain available in `video.tags`.
Unknown duration/language remains `null`; unknown availability remains `unknown`.
An unavailable seed raises `unavailable_item`; a provider failure retains its category
and recovery text. No private/deleted seed is guessed from the reference.

## Discovery and scoring

1. Validate the reference and integer limits (1–20 results, 1–100 candidates).
2. Reserve the complete worst-case read plan in both ledgers before any provider call.
   If either reservation fails, release the other and make zero reads.
3. Read seed metadata. Derive a public search query from the first usable field in
   title → tags → description order. Use at most 12 Unicode word tokens and 200 characters;
   punctuation/search operators are removed. This is deterministic lexical search, not
   semantic topic extraction. Unusable seed text raises `insufficient_data` before search.
4. Invoke the existing bounded retrieval helper once; exclude the seed before candidate
   metadata lookup, deduplicate and preserve unavailable/unresolved IDs and coverage.
5. Score full seed/candidate title, description and tags with the existing TF-IDF scorer.
   Rank positive scores descending with canonical ID as the exact-tie breaker.
   Search order is never used as a similarity score. Zero-overlap and unscorable candidates
   are counted separately; neither appears as a positive recommendation.

Each result includes the video ID, title, channel, known duration, canonical link, score
and matching reason. The response also includes seed summary, search query, distinct
candidate/scored/unscored/zero-overlap/result counts and original retrieval diagnostics.
Candidate count means usable returned metadata records, not raw search rows.
Scores are relative to this corpus, not probabilities or comparable scores across queries.

Empty results distinguish unavailable search, unavailable lookup, no remaining candidates,
unusable candidate text and no positive overlap. Truncation/missing data remains explicit.
See the [scoring contract](discovery-scoring-contract.md) and
[retrieval contract](discovery-candidates.md).

## Quota and provider integration

For `C` requested candidates, the plan holds one seed lookup plus `ceil(C/50)` metadata
requests and `ceil(C/50)` search requests. At the default bound this is three unit-bucket
requests and two search-bucket requests. The summary reserves one unit-bucket request.
Configured costs come from the shared ledgers; no separate per-user budget is created.

The provider's paged-read loop now stops after `ceil(max_results/50)` requests or a repeated
page token. Sparse/malformed responses therefore yield partial coverage instead of an
unbounded refill. This also affects personal-source/upload listings using that common loop;
review this behaviour with Kkshiteej. No provider interface or shared model changed.
Video ID lookups no longer send the unsupported `maxResults` parameter.

Because the provider has no per-request accounting receipt, the service conservatively
charges the maximum page count immediately before each provider method. Cache hits, early
last pages and failures can overcount local spending; this is not a remote usage meter.
Whole unused steps release their reservations. There are no retries or refill searches.
Exact per-request accounting, multi-process reservation coordination and final deadline/live
acceptance remain shared integration concerns; this increment does not certify them.

## MCP responses and verification

Results appear as both JSON text and structured content. Defined service errors use
`is_error=true` plus `{"error":{"category","message","recovery"}}`. Wrong JSON argument
types are rejected by MCP/Pydantic before execution; those SDK validation errors do not
use the application's error envelope. Boolean/string limits are not silently coerced.
Unexpected programming failures remain SDK errors rather than fabricated success responses.

Run:

```text
uv run --locked pytest tests/discovery tests/providers/test_youtube_provider.py
uv run --locked python examples/discover_fixture_videos.py
```

Tests cover FR-1/AT-01 ranking, ties, seed/duplicate exclusion, malformed URLs, missing tags,
unavailable seeds, empty reasons, quota failures, concurrent calls and actual MCP calls with
the fake provider. A scripted real-provider test exercises the complete five-request plan.
The example uses synthetic IDs; do not use them for a live request.

Channel parsing/sampling/similarity, `find_similar_channels` and `brain-ingest` are
implemented, with ten sourced ingestion outputs and evaluations. The
[Person 2 submission record](person-2-submission.md) replaces the historical progress
estimate and distinguishes completed implementation from external acceptance. See the [decision record](adr/005-video-discovery.md) and
[current handoff](workflow-session-14-handoff-kkshiteej.md).
