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
and makes zero personal-data requests in every state. Session 5 below adds denied-provider-call tests with the shared fake. Real OAuth
and cache-isolation verification remain pending.

Still owned by Srijan after Session 5: candidate acquisition
coordination, MCP adapters, saved-interest statistics, temporal comparisons,
`brain-refine`, `brain-query`, sourced research notes and full AT-03/04 evidence.
No OAuth, cache, live YouTube call, MCP feature registration or final acceptance
is claimed by this increment. See the [current handoff](candidates-session-6-handoff-srijan.md).

## Session 5 provider-backed collection

Srijan, 26 November 2026, with AI assistance. `collect_sources(account, personal,
public)` in `personalisation/collection.py` uses the existing `PersonalReader` and
`PublicReader` interfaces. It returns `SourceSnapshot` for `build_profile` or
`recommend_videos`. The tests use Kkshiteej's shared `FakeReadProvider`, including
a complete two-account collection → profile → real scorer → recommendation test.
There is no retrieval of recommendation candidates in this increment.

Access is checked before any provider method. All four non-authorised states make
zero invocations. Unknown accounts are rejected by the fake before a request is
made. All state is local to a call; concurrent accounts do not share profiles.
This establishes fixture behaviour, not OAuth identity or real cache isolation.

Collection uses one 500-item budget, in likes → subscription IDs → playlist refs
→ playlist entries order. Playlist refs **do count**, preventing an unbounded
scan of empty playlists. Duplicates and unresolved IDs returned by personal lists
consume budget before deduplication. Every personal list receives the remaining
positive budget; no call is made with zero. Public metadata lookup resolves already
counted IDs and does not double-count them. Duplicate refs are counted but opened
only once. Metadata requests contain unique IDs and never exceed 500.
`collection_item_count` records the actual consumed total, including refs; it is
not a unique-video count. This budget is independent of the 100 scoring candidates.

A collected empty list remains available with count zero. A source omitted because
the budget is exhausted has zero accepted records and is marked truncated: this
means incomplete coverage, **not** evidence that the source is empty. Failed or
unavailable whole sources are marked unavailable, never also truncated.
Provider pagination flags are retained. One unreadable playlist among readable
ones gives partial/truncated playlist coverage; if all attempted playlists are
unreadable and budget remains, the source is unavailable. When budget prevents
attempting the rest, it stays truncated. Empty successfully read playlists count
as readable. No global source budget or fair allocation across sources is implied.

Only `UNAVAILABLE_ITEM` is recoverable. An unavailable likes/subscription/playlist
listing makes that source unavailable. An unavailable channel lookup marks its
subscription source unavailable; individual unresolved channels yield partial
coverage. A failed video lookup retains the playlist's listed IDs as unavailable
and marks playlist coverage truncated. Access, scope, quota, rate-limit and all
other defined errors propagate immediately with their original recovery information;
no later read is made and there are no retries. Timeouts/outages still require
the team's missing shared error contract.

The personalisation-owned snapshot adds backward-compatible default fields:
`unavailable_channel_ids`, `unavailable_playlist_ids`, `fetched_video_ids`, and
`collection_item_count`. Shared provider/models/scoring contracts are unchanged.
`fetched_video_ids` includes listed playlist video IDs even when metadata resolution
fails, so recommendations cannot reintroduce them. Missing channel, playlist and
video totals are carried into profile/response `missing_fields` when nonzero.
Available records still deduplicate under the existing profile rule.

The snapshot timestamp is the latest timestamp from successful provider responses,
not a like/watch time or proof of a simultaneous snapshot. If every attempted read
raises recoverable failure, the fallback is current UTC collection-attempt time.
Per-source timestamps and playlist event history are not retained by this profile
collector; the later temporal-analysis service needs its own event records.

## Progress against the main work distribution

Assessment on 26 November 2026 against Person 3 in the parent workspace's
`fATE_PROJECT_WORK_DISTRIBUTION.md`. Days are work packages, not claims of elapsed
days or equal effort. This is not final SRS acceptance.

| Planned day | Current evidence and remaining work |
|---|---|
| 1: profile/report contracts and two-account fixtures | Profile contract and fixtures complete; analytical report contract/manual statistics expectations pending |
| 2: collection, deduplication, limits, coverage | Complete against the shared fake provider in Session 5 |
| 3: profiles and explainable recommendations | Offline core complete with supplied candidates; candidate acquisition and tool integration remain |
| 4: counts, medians and duration bins | Pending |
| 5: comparisons, cold starts and partial data | Cold starts/partial sources covered; temporal comparisons and history evidence pending |
| 6: MCP adapters and both brain skills | Pending |
| 7: isolation and analytical docs/evidence | Fixture account isolation covered; analytical documentation, tool/live/cache evidence and final AT-03/04 acceptance pending |

The strongest completed portion is the Day 2–3 offline core, with parts of Days 1,
5 and 7. A percentage would imply unmeasured effort equivalence. Remaining supporting
work includes three sourced notes, a distilled-note-linked design decision,
brain-refine/query evaluations, requirement/issue/PR/test/skill/note links and human
review. Existing CI is initial coverage only. Incremental commits are evidence of
actual work, not substitutes for these deliverables.
