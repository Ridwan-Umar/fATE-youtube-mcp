# Session 6 handoff to Srijan

**This is the repository's single current handoff.** Earlier handoffs remain in
Git history. Prepared by Ridwan (Person 2), with AI assistance, on 26 November 2026.
Human review remains required.

## Completed increment

Ridwan added [bounded public candidate retrieval](discovery-candidates.md):

- `retrieve_video_candidates(query, provider, *, max_candidates=100, excluded_video_ids=())`
  uses only the existing `PublicReader`.
- One bounded search, then at most one metadata lookup; no refill searches or retries.
- Deduplication, caller exclusions and unavailable-record filtering happen before scoring.
- Search/lookup coverage stays separate; missing requested IDs are explicitly unresolved.
- The [fake-provider example](../examples/score_fake_provider_videos.py) now calls the
  service and the real scorer, showing search order versus rank order.
- [Candidate tests](../tests/discovery/test_candidates.py) cover limits, errors,
  partial metadata, exclusions, concurrency and real fake-to-scorer integration.

The scorer, shared models/provider interfaces, personalisation code and locked
dependencies are unchanged. No live calls, OAuth, quota/cache controls, writes or
feature tools were added. The infrastructure and personalisation work from Sessions
3–5 remains in place; [personalisation.md](personalisation.md) documents it.

## Why Srijan is next

Your source collector and recommendation service can now be connected to public
candidate acquisition. This is Person 3's orchestration task. Ridwan owns the
retrieval service; Kkshiteej owns provider access/quota infrastructure; Aditya can
continue playlist eligibility, constraints and proposals independently.

## Setup and example

```text
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run python examples/score_fake_provider_videos.py
```

The example excludes its supplied seed, removes one duplicate, reports an
unavailable video and ranks the remaining metadata. It is not a complete FR-1
tool: seed reference parsing and search-query derivation are still pending.

## Next bounded task for Srijan

Build an offline orchestration entry point inside `personalisation/` that accepts
an account and an **explicit topic** and connects:

```text
access/input validation → collect_sources → build_profile
    → retrieve_video_candidates → recommend_videos
```

1. Validate access and wrapper inputs before performing reads. A denied account
   must not trigger personal collection or public candidate search.
2. Collect sources and build the profile using existing functions. Empty or unusable
   interests should give seed/topic guidance without unnecessary candidate search.
3. Pass the explicit topic to retrieval and exclude
   `profile.source_video_ids | profile.unavailable_video_ids`. These include fetched
   source IDs even where metadata resolution failed. Do not infer that all previously
   watched videos are excluded; only the fetched subset is known.
4. Pass `retrieved.items` to `recommend_videos` with the same account/snapshot and
   real scorer. Pass explicit unavailable IDs through its existing argument if needed.
5. Preserve retrieval coverage in the new response alongside source and ranking
   coverage. Do not label a failed/unavailable search as an ordinary empty result
   or erase search truncation when the scorer returns fewer items.
6. Keep topic selection from personal interests as a documented future policy;
   do not blindly send private profile text to a live API. This increment can use
   explicit topics and the shared fake only.

Useful imports:

```python
from youtube_mcp.discovery.candidates import retrieve_video_candidates
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.personalisation.collection import collect_sources
from youtube_mcp.personalisation.profiles import build_profile
from youtube_mcp.personalisation.recommendations import recommend_videos
```

After building `profile`, retrieval can be called as follows:

```python
retrieved = retrieve_video_candidates(
    topic,
    public_reader,
    max_candidates=100,
    excluded_video_ids=profile.source_video_ids | profile.unavailable_video_ids,
)
```

See [the retrieval result table](discovery-candidates.md) for all fields. The cap
applies before exclusions, so fewer than 100 candidates is expected. Do not add an
unbounded refill loop. Unknown availability is not proof of playability. Keep
zero-score and insufficient-text results distinct when building user guidance.

## Tests Srijan should add

- Two-account collection → topic search → metadata retrieval → real ranking.
- Denied access and invalid wrapper inputs produce no provider calls.
- Empty/insufficient profiles do not unnecessarily search.
- Source IDs with missing metadata cannot reappear as recommendations.
- Duplicate/excluded/unavailable candidate diagnostics and source coverage survive
  into the final result.
- Empty search, unavailable search, truncated search and unresolved lookup IDs are
  distinguishable; fatal provider errors stop without retries.
- Existing result limits and the separate 100-candidate cap are respected.

Do not take over Ridwan's parsing/channel tools or Aditya's playlist workflow in
this increment. Stop after candidate-acquisition integration and its evidence, then
prepare the next single handoff based on the remaining dependency.

## Shared constraints and unfinished infrastructure

- Provider methods are synchronous; missing values remain `None`. The scorer is
  stateless and accepts at most 100 unique text documents per call.
- `FakeReadProvider` supplies offline public/personal reads only. Its call log is
  not a count of API pages or quota units; see [fake-provider.md](fake-provider.md).
- Personal source snapshots are internal data, not authentication. Live OAuth,
  account-scoped caches, retention/deletion and quota enforcement remain Person 1 work.
- Source collection has one combined 500-item budget including playlist references
  and entries. It is separate from the candidate cap.
- Keep SDK v2 `MCPServer` and the existing `register(server, provider)` shape. The
  server still exposes no feature tools.
- Metadata is untrusted. Positive overlap is not teaching quality, spoken-language
  evidence, playlist eligibility or human confirmation.
- Aditya and Kkshiteej must agree on quota reservations and uncertain-write/outage
  representation before live playlist integration. No new shared interfaces were
  invented in Session 6.
- CI currently covers locked sync/build/lint/tests/examples. Secret scanning,
  skill metadata and brain-schema/link checks remain pending; no successful GitHub
  CI run is claimed by local verification.

## Ownership still in force

| Owner | Remaining work |
|---|---|
| Srijan | Candidate acquisition integration next; statistics, periods, MCP adapters, brain-refine/query, notes/ADR and acceptance evidence |
| Ridwan | Reference parsing, summaries, seed-query strategy, channel sampling, discovery adapters, brain-ingest/schema and remaining evidence |
| Kkshiteej | Live provider, OAuth, quota/cache/retries, writes, deletion, resources, remaining CI, local-check and architecture/setup |
| Aditya | Playlist eligibility/selection, proposals, trusted confirmation, creation/recovery and video-to-playlist |

This increment adds the bounded retrieval part of Person 2's original allocation.
It does not complete the full similar-video or similar-channel feature. Teammates
retain responsibility for meaningful notes, design decisions, reviewed changes and
requirement-to-test/skill/note traceability.

## Verification

Checks executed during this assisted development session on 26 November 2026,
on Windows with Python 3.12.16 and the unchanged dependency lockfile:

| Check | Actual result |
|---|---|
| Locked offline dependency sync | Passed |
| Full offline suite | 409 passed, including 62 new candidate-retrieval cases |
| Candidate-retrieval tests | 62 passed |
| Ruff lint and format | Passed; 52 Python files formatted consistently |
| Wheel and source-distribution build | Passed; new candidates module verified in the wheel |
| All three existing offline examples | Passed |
| Updated retrieval example | Verified expected scores/order, one duplicate, seed exclusion and unavailable ID |
| Documentation links | Passed; exactly one current handoff remains |
| Shared interfaces, dependencies and personalisation implementation | Unchanged |
| Live YouTube, OAuth, quota/cache and real-client acceptance | Not exercised |

The full suite ran outside the execution sandbox because the existing Windows
event-loop tests need local sockets blocked within it. No application code was
changed to bypass that restriction. Tests and examples use synthetic data only.
These are local results, not a claim of published changes, GitHub CI success or
completed feature acceptance.
