# Bounded public video candidates

- **Owner:** Ridwan — Person 2, with AI assistance; human review remains required.
- **Date:** 26 November 2026
- **Scope:** Explicit-topic candidate retrieval through the existing `PublicReader`, independently of scoring.

[candidates.py](../src/youtube_mcp/discovery/candidates.py) implements the retrieval
increment from Session 5's handoff. It advances FR-1.2 and supports FR-3 candidate
acquisition and TQ-2 provider-boundary testing. It is not complete FR-1/FR-3 or live
YouTube acceptance.

## Interface

```python
def retrieve_video_candidates(
    query: str,
    provider: PublicReader,
    *,
    max_candidates: int = MAX_CANDIDATE_VIDEOS,
    excluded_video_ids: Collection[str] = (),
) -> VideoCandidates: ...
```

All caller arguments are checked before provider access. `query` must be a
nonblank string; only leading/trailing whitespace is removed before search. This
function does not lowercase, rewrite or derive a query from private interests.
`max_candidates` must be an integer from 1 to 100; booleans are invalid.
Exclusions accept a finite collection such as a list, tuple, set or frozenset of
nonblank strings, not a string, mapping or generator. Duplicate exclusions are
harmless. ID syntax/URL parsing is not implemented here; IDs are opaque strings,
consistent with the shared fake's current interface.

Invalid arguments raise the existing `YouTubeMcpError(INVALID_INPUT)` and make
zero provider calls. All provider exceptions propagate without retries or
conversion into a misleading empty success, including `UNAVAILABLE_ITEM`.
Unavailable individual records represented in a successful `Collected` response
are handled through the result metadata below.

## Bounded retrieval algorithm

1. Call `search_video_ids(query.strip(), max_candidates)` once.
2. Preserve the returned search order, raw IDs and search coverage. Deduplicate
   IDs by first occurrence, then remove caller exclusions and IDs explicitly
   reported unavailable by the search response.
3. If any IDs remain, call `get_videos` exactly once with those unique IDs.
   Otherwise skip lookup entirely; do not call it with an empty sequence.
4. Exclude explicitly unavailable IDs and returned videos marked `UNAVAILABLE`.
   Restore the first-search-occurrence order even if a provider reorders metadata.
5. Preserve metadata coverage separately and report requested IDs for which no
   record or explicit unavailable status was supplied as **unresolved**.

The cap is a search-row budget **before** deduplication, exclusions and metadata
resolution, not a promise to return that many eligible videos. `items` and
`unavailable_ids` in the search response together must fit the requested budget.
There are no refill searches. For example, four search rows `[A, B, C, C]` with
`A/B/C` excluded produce zero candidates, one duplicate and no metadata call.

At most two provider method invocations occur per successful retrieval. This is
not a claim about HTTP request count, pagination cost or quota units: the provider
owns those details. The video/channel workflow services now reserve their complete
read plans before calling retrieval. Account-bound recommendation workflows enforce
their access policy separately; this low-level helper does not replace either guard.

## Result fields

| Field | Meaning |
|---|---|
| `items` | Unique usable returned `Video` records in search order, at most 100 |
| `search_limit` | Requested raw search-row cap |
| `searched_ids` | Search response `items`, preserving its order and duplicates |
| `requested_ids` | Unique nonexcluded IDs passed to metadata lookup; empty if skipped |
| `duplicate_count` | Repeated occurrences in `searched_ids`, before other filtering |
| `excluded_ids` | Unique searched IDs matching caller exclusions, in search order |
| `unavailable_ids` | Sorted union of explicitly unavailable IDs and records marked unavailable |
| `unresolved_ids` | Requested IDs missing from lookup and not explicitly unavailable, in request order |
| `search_coverage` | Original search `Coverage`, including counts, timestamps, missing fields and flags |
| `lookup_coverage` | Original lookup `Coverage`, or `None` when lookup was not invoked |

The two coverage records describe provider results before caller filtering; they
are not recomputed as candidate counts. Use `len(items)` for final candidates and
the diagnostic fields for exclusions/losses. An ID may appear in both excluded
and unavailable diagnostics if the provider explicitly reports it unavailable;
these are evidence sets, not mutually exclusive count buckets. Metadata retrieval
does not change or fabricate source timestamps.

An empty collected search has `source_counts[SEARCH] == 0`; an unavailable search
instead has `SEARCH` in `unavailable_sources`. Both skip lookup, but are not the
same outcome. An unavailable lookup leaves requested IDs unresolved rather than
asserting that every video was deleted. A partially returned lookup retains its
pagination flags and reports omitted IDs separately.

`UNKNOWN` availability, unknown duration/language, live status and empty text are
preserved on returned videos. Retrieval does not claim playability or playlist
eligibility. The scorer may produce `None` for textless videos; Aditya must still
enforce all hard playlist constraints. No topic-relevance threshold is applied.

## Provider contract failures

A provider exceeding the requested search budget, returning blank search IDs,
returning records for an unavailable source, or returning duplicate/unrequested
metadata identities is rejected with the existing `INVALID_INPUT` category and
provider-correction guidance. No new shared error category is introduced.
Explicit unavailable IDs take precedence over a returned record for the same ID.
Requested records silently omitted by the provider are disclosed as unresolved.

The tests use the real shared fake for normal behaviour, exclusions, errors and
concurrent calls. Autospecced readers cover partial responses and provider contract
violations that the shared fake deliberately cannot produce.

## Use with the scorer

```python
from youtube_mcp.discovery.candidates import retrieve_video_candidates
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document

retrieved = retrieve_video_candidates(
    "python loops", provider, max_candidates=100, excluded_video_ids=source_video_ids
)
scores = TfidfMetadataScorer().score(
    "python loops", tuple(video_to_document(video) for video in retrieved.items)
)
```

Here `provider` is a `PublicReader` and `source_video_ids` is a caller-supplied
collection. Search order is not rank order. The scorer sorts independently and
does not perform retrieval. For a complete offline fixture example, run:

```text
uv run python examples/score_fake_provider_videos.py
```

For recommendations, pass `retrieved.items` to Srijan's existing
`recommend_videos`, together with the appropriate account and snapshot. Preserve
the entire retrieval result (or its documented diagnostics) alongside the existing
recommendation coverage; that coverage alone cannot describe discarded search rows
or provider truncation. Do not send a private profile as a live search query without
the eventual authorised workflow. Srijan owns topic selection and orchestration.

## Remaining discovery scope

Reference parsing, metadata summaries, seed-to-query strategy, channel sampling,
discovery MCP tools and brain-ingest remain separate Person 2 increments. Shared
provider/models/scoring signatures, dependencies, personalisation services and CI
are unchanged. The existing CI already runs the updated fake-provider example.

See the [current handoff](workflow-session-14-handoff-kkshiteej.md) for actual check
results and the next integration task.
