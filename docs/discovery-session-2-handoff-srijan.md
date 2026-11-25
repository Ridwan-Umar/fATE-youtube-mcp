# Session 2 handoff to Srijan

**This is the repository's single current handoff.** It consolidates the still-relevant infrastructure and Session 1 guidance with the working Session 2 scorer. Earlier handoffs remain in Git history; teammates can start here without reading them.

- **Prepared for:** Srijan — Person 3
- **Prepared by:** Ridwan — Person 2, with AI assistance; human review remains required
- **Date:** 25 November 2026
- **Purpose:** Continue recommendation and saved-interest development using the working metadata scorer.
- **Scope:** Session 2 completes text preparation and scoring, not Ridwan's entire discovery portion or the complete product.

## Why Srijan should continue next

Recommendations consume metadata relevance scores directly, so Srijan is the natural next owner to build on this increment. Build a small offline recommendation workflow that accepts authorised-source fixtures, forms a documented interest profile and ranks an independently supplied candidate list.

Aditya can simultaneously work on playlist constraints, eligibility filters and proposal state. Kkshiteej should continue the shared fake provider, CI and access infrastructure. Neither teammate needs to wait for all of Ridwan's discovery tools. This handoff does not transfer the rest of Person 2's responsibilities to Srijan.

## Ready to use

| Artifact | What it supplies |
|---|---|
| [contracts.py](../src/youtube_mcp/discovery/contracts.py) | Stable method shape from Session 1: `MetadataScorer.score(query, candidates)` |
| [text.py](../src/youtube_mcp/discovery/text.py) | `video_to_document(video)` prepares title, description and tags |
| [similarity.py](../src/youtube_mcp/discovery/similarity.py) | `TfidfMetadataScorer` computes real TF-IDF/cosine scores and matching reasons |
| [Scoring contract](discovery-scoring-contract.md) | Full validation, ordering, preprocessing and ownership details |
| [Synthetic catalog](../tests/fixtures/discovery/catalog.json) | Shared video/channel examples, including ties and missing metadata |
| [Runnable example](../examples/score_fixture_videos.py) | Real scoring over fixtures; no credentials required |
| [Algorithm tests](../tests/discovery/test_similarity.py) | Known numerical result, ranking, ties, errors, Unicode and repeated/concurrent calls |

The scoring method signature is unchanged. `pyproject.toml` now adds `scikit-learn>=1.9,<2`, and `uv.lock` records the exact installation. Sync the lockfile before running this code; do not independently install a different package set.

## Setup and first verification

From the repository root, with Python 3.12 and uv available:

```text
uv sync --locked
uv run pytest
uv run ruff check
uv run ruff format --check
uv run python examples/score_fixture_videos.py
```

The example returns scored IDs `fATEvid0002`, `fATEvid0003`, `fATEvid0005`, followed by the zero-overlap `fATEvid0004` and unscored `fATEvid0006`. Equal metadata is ordered by ID. These fixture identifiers must never be sent to YouTube.

## Shared infrastructure guidance

Kkshiteej's existing foundation includes the Python package, [shared limits](../src/youtube_mcp/config.py), [data models](../src/youtube_mcp/models.py), [error types](../src/youtube_mcp/errors.py), [provider interfaces](../src/youtube_mcp/providers/base.py) and [MCP server registration](../src/youtube_mcp/server.py).

- Provider calls are synchronous. Use ordinary `def` functions and the narrowest interface needed: `PublicReader`, `PersonalReader` or `PlaylistWriter`. Implementations must support concurrent calls safely.
- Missing metadata remains `None`; empty text/tags are distinct from missing data. Known duration is positive. Shared models reject unknown fields and disallow field reassignment; coordinate model changes.
- Public discovery methods include `get_videos`, `get_channels`, `get_channel_by_handle`, `search_video_ids`, `search_channel_ids` and `list_upload_video_ids`. Search/upload methods return IDs; fetch metadata separately before scoring.
- Unusable requested IDs are listed in `Collected.unavailable_ids`; an unresolved handle raises `UNAVAILABLE_ITEM`. Defined provider failures use `YouTubeMcpError` with a category, message and recovery guidance.
- Titles, descriptions and other metadata are untrusted data. Provider order is not a relevance score, and metadata cannot authorise writes.
- The locked MCP SDK is version 2: import `MCPServer` from `mcp.server`. Feature modules expose `register(server: MCPServer, provider: YouTubeProvider) -> None`; the server accepts these registration functions.
- Until a shared fake provider is available, use `unittest.mock.create_autospec` on the appropriate provider interface with synthetic model results. This checks signatures, not actual provider behaviour. Discovery fixture loaders and test-mock examples remain in `tests/discovery/`.

The provider methods are still abstract signatures, and the server exposes no feature tools. Kkshiteej's next work is the configurable fake provider and initial CI, followed by real reads, OAuth, quota/caching/retries, write primitives, disconnection/deletion, resources and `local-check`.

Open coordination points carried forward:

| Point | Owner |
|---|---|
| Confirm shared synchronous signatures and coordinate changes | All teammates |
| Confirm whether category IDs suffice or category names are needed | Srijan |
| Agree how uncertain writes, timeouts and provider outages are represented | Aditya and Kkshiteej, with team review |
| Define quota-reservation signatures before playlist integration | Aditya and Kkshiteej |

The scoring contract records the current discovery decision to retain separate video/channel searches; channel statistics are not required for the initial metadata method.

## Calling the real scorer

```python
from youtube_mcp.discovery.contracts import MetadataScorer
from youtube_mcp.discovery.similarity import TfidfMetadataScorer
from youtube_mcp.discovery.text import video_to_document

scorer: MetadataScorer = TfidfMetadataScorer()

# candidate_videos: a caller-supplied list of unique shared Video models.
# profile_text: a nonblank string derived from available authorised interests.
documents = tuple(video_to_document(video) for video in candidate_videos)
results = scorer.score(profile_text, documents)
```

Each result contains `item_id`, `score` and `reason`. Retain your ID-to-video mapping to attach titles, links and other display fields. Results are already ordered by descending score with ID tie-breaking; unscored items come last.

`None` means no usable candidate text. `0.0` means text was evaluated but had no overlapping terms. Do not report either as a relevant recommendation. Scores are relative to one call's corpus, so do not merge rankings from separate scoring batches by comparing raw scores.

## Srijan's next bounded task

Implement an offline profile-and-ranking service in your own `personalisation/` package, using existing models and an injected `MetadataScorer`:

1. Create synthetic likes, subscriptions and playlist-source fixtures for two accounts. The existing discovery catalog is sample video data, not a complete personal-source fixture suite.
2. Document your profile-building rule, including how each source contributes. Use only actual available metadata. Define how subscription channel metadata contributes rather than pretending subscriptions are liked videos.
3. Deduplicate videos across collected sources. Keep source counts, unavailable sources and truncation visible. Respect the combined 500-item source limit.
4. Build profile text from the authorised data. An empty profile should return seed/topic guidance rather than calling the scorer with an empty query. Handle `INSUFFICIENT_DATA` for nonblank profiles with no usable tokens.
5. Accept a separate candidate set, deduplicate it, exclude fetched source video IDs and unavailable items, and bound the set to 100 before scoring. Candidate discovery and provider access remain separate from the scorer.
6. Call the scorer once on that bounded set. Apply the feature result limit and your documented relevance policy, attach reasons/coverage and provide a useful empty result where necessary.
7. Test the recommendation orchestration with both an injected mock and the real scorer. Include one cross-module fixture test through shared `Video` models → text preparation → real ranking → your response construction.

Keep scope small for the first increment: source/profile handling and candidate ranking against fixtures. Personal-source retrieval, MCP registration and live OAuth can be added as their dependencies become available.

Suggested meaningful commits:

```text
test(personalisation): add two-account source fixtures
feat(personalisation): build source-aware interest profiles
feat(personalisation): rank supplied candidates with metadata scorer
```

Tests should accompany each implemented behaviour. These are suggested future commits, not work already performed.

## Tests Srijan should own

- All three personal-source types contribute according to the documented rule.
- Duplicate videos do not inflate counts or source weighting unintentionally.
- Fetched source videos and duplicate candidates are excluded before scoring.
- Empty/partial profiles produce accurate guidance and source coverage.
- Denied access makes no personal-data call.
- Account A cannot obtain account B's sources, recommendations or cached results.
- Zero/unscored results are not labelled relevant; provider/scorer failures map to useful responses.
- Result limits are enforced separately from the 100-candidate scoring cap.

The scorer stores no fitted corpus across calls, but that alone does not establish full account isolation. Srijan owns isolation through the personalisation workflow; Kkshiteej owns the corresponding provider/cache controls.

## Aditya and Kkshiteej dependencies

| Teammate | Immediate action | Important boundary |
|---|---|---|
| Aditya | Use `video_to_document` and the scorer with topic/seed text while developing constraints and proposals | Scoring does not enforce language, known duration, live status, availability, consent or quota |
| Kkshiteej | Continue shared fake-provider implementation and CI; sync the new dependency lockfile | Scorer uses no provider or credentials and does not change shared models or server registration |

A relevance threshold still requires a documented decision and evaluation. Neither a positive score nor matching title language proves that a candidate satisfies a playlist's topic or spoken-language constraints.

## Work still owned by Ridwan

- Video/channel reference parsing and validation.
- Metadata-based summaries and user-facing limitations.
- Candidate retrieval, seed exclusion, channel upload sampling and complete discovery workflows.
- Discovery MCP adapters and end-to-end feature tests.
- `brain-ingest`, sourced research notes and the remaining discovery documentation/evidence.

Stopping after Session 2 creates a useful handoff point, not completion of Person 2. Any reassignment of these remaining tasks must be explicit within the team.

## Verification and limitations

Checks executed during the assisted development session on 25 November 2026, on Windows 11 with Python 3.12.16 and scikit-learn 1.9.1:

| Check | Actual result |
|---|---|
| Full offline test suite | 68 passed, including 31 added in Session 2 |
| Ruff lint | Passed |
| Ruff formatting | Passed; 31 Python files formatted consistently |
| Runnable fixture example | Passed; returned the documented order, a zero score and an unscored result |
| Scoring benchmark | 100 candidates, 5 warm-ups, 100 serial measured calls; 100/100 completed within 2 seconds |
| Measured scoring latency | 95th percentile 0.0019251 seconds; maximum 0.0022286 seconds on this machine |
| Live YouTube operations | Not run |
| Real MCP client application | Not run; existing automated server tests passed |

Reproduce the informational benchmark with:

```text
uv run python scripts/benchmark_discovery.py
```

The benchmark cycles the checked-in catalog's short metadata across 100 unique IDs and reports a fixture hash, environment and timing. It excludes network access and initial library imports. Reference 8 GB hardware has not been verified, so these measurements do not establish final NFR-P1 acceptance or performance on large descriptions.

The full suite was run outside the execution sandbox because its local-socket restriction blocks the existing Windows event-loop tests. No project code was changed to bypass that restriction. The checks used the locked project environment. No live YouTube operations or real MCP-client demonstration are part of this session. Contract-specific teammate acceptance remains to be recorded.
