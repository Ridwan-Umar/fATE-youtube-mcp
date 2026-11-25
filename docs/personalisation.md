# Offline personalisation increment

Owner: Srijan (Person 3), 25 November 2026, with AI assistance.
This session implements the bounded task in Ridwan's Session 2 handoff, not all
of Person 3's seven-day work. Shared contracts and dependencies are unchanged.

## Source and profile contract

`SourceSnapshot` contains already collected likes (`Video`), subscriptions
(`Channel`) and playlist videos (`Video`), an opaque account ID, unavailable
video IDs, source coverage and a timezone-aware collection timestamp. An empty
source means successfully collected with zero entries; a missing/failed source
must be explicitly listed in `unavailable_sources`. Partially collected sources
use `truncated_sources`. No collection timestamp is a like or watch timestamp.

`build_profile(account, snapshot)` requires authorised access and matching
account ownership. It makes no provider calls and keeps no cache or global
personal state. The eventual trusted provider adapter must establish ownership;
caller-supplied account strings are not authentication or proof of consent.

The text budget consumes at most 500 input entries in this fixed priority:
likes, subscriptions, playlists. Duplicates and unavailable entries consume
budget too, so this cannot hide overcollection by deduplicating first. Sources
with omitted entries are marked truncated. This offline safeguard does not
replace the future collector's obligation to bound actual provider requests.

Each unique available video contributes title, description and tags once through
Ridwan's `video_to_document`. Likes take precedence over playlist metadata; the
first record wins within a source. Each unique subscription contributes its
actual channel name and description once. There are no invented upload videos,
category names, recency boosts, duration weights or explicit source multipliers.
Longer metadata and repeated words can have greater lexical influence. Category
IDs suffice for this increment; future category reports can label raw IDs until
an agreed name mapping exists.

Coverage counts unique usable IDs **within each accepted source**. A video in
both likes and playlists appears in both source counts but only once in profile
text and `unique_video_count`; never sum source counts as a unique-video total.
Subscriptions have a separate count. Missing descriptions/tags are counted on
unique accepted records; empty fields differ from `None`. No unavailable record
contributes text. All fetched source video IDs, including entries beyond the
profile budget, remain excluded from future recommendations. Explicit unavailable
IDs override conflicting metadata. Text is ordered by ID after deduplication.

Blank profiles offer seed/topic guidance. Metadata remains untrusted data, never
instructions or permission to perform writes. Saved interests are not watch history.

## Ranking contract and policy

`recommend_videos(account, snapshot, candidates, scorer, *, limit=20,
unavailable_candidate_ids=frozenset())` builds the profile and ranks an independent
sequence of shared `Video` models. The supplied `MetadataScorer` can be Ridwan's
real `TfidfMetadataScorer` or an autospecced test double. No shared interface was
changed. This demonstrates compatibility, not recorded human teammate acceptance.

Candidates are deduplicated by ID, with first metadata winning. Any explicit
unavailable ID or unavailable duplicate overrides that metadata. Fetched source
IDs are excluded first, then unavailable IDs. These exclusion counts are disjoint.
Unknown availability remains eligible and remains explicitly unknown in the
response; it is not proof of playability. The first 100 remaining candidates in
caller order are scored in **one** call. The caller owns candidate retrieval and
its ordering; different bounded sets can yield different scores. The real scorer
orders by descending score, then ID for ties. The service preserves that order.

The initial relevance policy returns only **positive lexical overlap** (`score > 0`),
with at most the requested 1–20 results. This is a documented baseline, not a
calibrated quality threshold, probability, semantic match or playlist eligibility
decision. Zero-overlap and unscored items are excluded. Reasons come unchanged
from the scorer. Scores from different calls must not be compared or merged.
Responses include ranks, shared video metadata, encoded watch links, source
coverage and candidate coverage. Synthetic example links must never be requested.

Candidate coverage records supplied entries, duplicates, each exclusion, eligible
unique candidates, omissions at the 100-item cap, and omissions at the result
limit. `scored` counts documents for which the scorer returned results, including
`unscored` documents without usable text; `zero_overlap` is distinct. On a cold
start or scoring failure, `scored` is zero. Source coverage remains visible even
when no recommendations can be returned.

Empty profile text skips scoring and suggests a seed/topic. A nonblank query
without usable tokens maps `INSUFFICIENT_DATA` to an empty response with recovery
guidance and the original error information. No eligible candidates or no
positive matches produce distinct guidance. Other defined scorer failures
propagate unchanged, including category and recovery, for a future MCP adapter.
Provider failures are outside this offline service; collection and error mapping
must be implemented and tested with the future provider adapter.

## Run and remaining scope

```text
uv sync --locked
uv run pytest tests/personalisation
uv run python examples/recommend_fixture_videos.py
```

The example returns `candidate-code` for account A and `candidate-bread` for B.
Tests cover shared models → text preparation → real TF-IDF scorer → responses,
mocked scorer calls, budgets, exclusions, cold starts, errors, and repeated and
concurrent calls for two accounts. Access checks reject mismatched snapshots and
all non-authorised states before scoring. This service has no provider dependency
and makes zero personal-data requests in every state. Actual denied-provider-call
and cache-isolation tests remain mandatory when retrieval/caching are connected.

Still owned by Srijan: bounded personal-source retrieval, candidate acquisition
coordination, MCP adapters, saved-interest statistics, temporal comparisons,
`brain-refine`, `brain-query`, sourced research notes and full AT-03/04 evidence.
No OAuth, cache, live YouTube call, MCP feature registration or final acceptance
is claimed by this increment. See the [current handoff](personalisation-session-3-handoff-kkshiteej.md).
