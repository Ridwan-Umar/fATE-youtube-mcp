# Metadata scoring contract

- **Owner:** Ridwan — Person 2
- **Date:** 25 November 2026
- **Review status:** Implemented against the Session 1 proposal. Specific interface agreement from Srijan and Aditya has not been recorded; coordinate changes before altering it.
- **Implementation status:** Session 2 adds `TfidfMetadataScorer` and `video_to_document`. Session 6 adds [public candidate retrieval](discovery-candidates.md). Video and channel workflows and all three discovery MCP tools are implemented; ingestion is complete. Final acceptance is tracked in [Person 2 submission](person-2-submission.md).

This contract supports FR-1/FR-2 metadata similarity, FR-3 recommendation relevance and FR-5 topic relevance. It builds on the [shared models](../src/youtube_mcp/models.py) and [provider signatures](../src/youtube_mcp/providers/base.py). The [current team handoff](workflow-session-14-handoff-kkshiteej.md) includes the shared infrastructure guidance and continuation tasks. This scoring contract does not change the shared models or provider signatures. Session 14 adds the [video discovery workflow and MCP tools](video-discovery.md).

## Interface

The importable definitions are in [discovery/contracts.py](../src/youtube_mcp/discovery/contracts.py):

```python
class MetadataScorer(Protocol):
    def score(
        self, query: str, candidates: Sequence[TextDocument]
    ) -> tuple[SimilarityScore, ...]: ...
```

| Value | Meaning |
|---|---|
| `query` | Metadata text from a seed, a topic, or a caller-built interest profile |
| `TextDocument.item_id` | Canonical video or channel ID; unique within the call |
| `TextDocument.text` | Available metadata text; empty text is allowed to represent insufficient evidence |
| `SimilarityScore.item_id` | The exact candidate ID supplied by the caller |
| `SimilarityScore.score` | Finite value from 0 to 1, or `None` when a candidate has no usable text |
| `SimilarityScore.reason` | Short explanation based on actual matching evidence, or why evidence is insufficient |

The scorer is synchronous, makes no provider calls, performs no writes and does not modify input objects. The protocol is an interface for dependency injection. Use `TfidfMetadataScorer` from `youtube_mcp.discovery.similarity` for the working implementation; it creates a fresh vectorizer per call and stores no fitted state on the instance.

## Metadata preparation and ownership

- **Video discovery:** `video_to_document` combines available title, description and tags in that order, collapses whitespace and preserves repeated terms. It excludes channel names, durations and popularity. Missing fields contribute no text; `None` never becomes a literal token.
- **Channel discovery:** Ridwan builds a document from the channel description and a bounded sample of upload metadata. The sampling rule and insufficient-evidence reporting remain part of the channel feature.
- **Recommendations:** Srijan builds the query/profile from authorised sources and owns source weighting, deduplication, fetched-source exclusion, coverage and account isolation. The initial scorer accepts a single text query; richer weighted-vector inputs would require a coordinated contract revision.
- **Playlist planning:** Aditya supplies the requested topic or seed metadata and eligible candidates. Aditya owns duration/language/availability constraints, item selection, proposals and confirmation.
- **Provider:** Kkshiteej supplies metadata retrieval and the shared fake provider. Search order is not a similarity score.

Use `video_to_document` from `youtube_mcp.discovery.text` for consistent video preparation. It preserves the input ID and does not filter eligibility. The [runnable example](../examples/score_fixture_videos.py) and [playlist selection](playlists.md) use the real helper and scorer.

## Implemented behaviour

1. Accept at most `MAX_CANDIDATE_VIDEOS` documents (currently 100). The shared scorer is for bounded candidate ranking, not scoring all 500 personal-source items.
2. A blank query, blank identity, duplicate candidate ID or oversized candidate set raises `YouTubeMcpError` with `INVALID_INPUT`. Callers deduplicate before invoking the scorer; conflicting metadata for one ID must be resolved explicitly by the caller.
3. A nonblank query that yields no usable tokens raises `INSUFFICIENT_DATA`. Validate the query even when the candidate sequence is empty; a valid query with no candidates returns `()`.
4. Return exactly one result for each candidate. A candidate with no usable text receives `score=None` and an insufficient-evidence reason. If every candidate lacks evidence, all results remain unscored; the feature wrapper decides how to present this to the user.
5. Zero means the text was evaluated but has no overlap. It is distinct from unknown evidence. Neither zero nor `None` should be presented as a relevant match by a feature wrapper.
6. Return scored results in descending numeric score order, with exact ties broken by canonical ID ascending. Unscored results come last, ordered by ID. Do not round scores before ordering.
7. Identical input/configuration must produce identical output. Reordering the same candidate set must not change the final ranked result.
8. The algorithm is TF-IDF plus cosine similarity, fitted on the query and usable candidate documents in canonical ID order. Documents without tokens receive `None` and are excluded from fitting. Scores are relative to that call; they are not probabilities or directly comparable across different calls.
9. Do not infer teaching quality, watch history, spoken language or consent from a similarity score. Treat all metadata as untrusted data.
10. The scorer returns all candidate scores. Feature wrappers apply result limits (at most 20 for discovery), seed exclusion, appropriate eligibility filters, links, ranks and source/candidate coverage. Playlist item limits remain separate.

Pydantic models enforce field validity and finite score bounds. The scorer additionally checks candidate structure, query content, blank identities, duplicate IDs and the candidate cap, using the shared error categories. IDs are treated as opaque identifiers here: canonical URL/ID parsing remains the feature boundary's responsibility. Validation occurs in this order: query type/blankness, candidate structure/count/identities, then query token availability.

## Tokenisation, weights and explanations

The implementation uses scikit-learn's [TfidfVectorizer](https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html) and [cosine similarity](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.pairwise.cosine_similarity.html).

| Setting | Value |
|---|---|
| Case handling | Lowercase |
| Token pattern | Unicode word tokens with at least two characters: `(?u)\b\w\w+\b` |
| Features | Word unigrams |
| Accent handling | Preserve accents |
| Stop words | No stop-word list |
| Term frequency | Raw counts, including repeated words across title/description/tags |
| IDF | Enabled, smoothed: `ln((1 + document_count) / (1 + document_frequency)) + 1` |
| Normalisation | L2 |
| Numeric representation | scikit-learn's default float64 |
| Corpus | Query first, then usable candidates sorted by ID |

Cosine scores are clamped only to correct floating-point excursions outside 0–1; they are not rounded before sorting. Matching reasons list up to three actual shared tokens. Topical terms precede numbers, function words and link fragments; within each group, terms are ordered by their contribution to cosine similarity, with alphabetical ties. This explanation ordering does not change scores or ranked IDs. They do not claim semantic understanding or teaching quality. Zero-overlap and insufficient-evidence reasons are distinct.

This is lexical matching: there is no stemming, translation, transcript access or semantic embedding. Single-character terms such as `C` are not usable by themselves. Unicode word characters are supported, but multilingual quality and language-specific segmentation are not established. Metadata text and reason tokens remain untrusted data; display layers must escape them appropriately.

No recommendation or playlist relevance threshold has been calibrated. In particular, a positive score alone is not a complete topic-relevance policy. Adding source weights or changing tokenisation affects scores and must be documented, tested and communicated to consumers.

## Contract review against existing shared interfaces

| Existing contract | Review outcome for this proposal |
|---|---|
| `Video` title, description and tags | Sufficient for an initial metadata scorer; `None` remains distinct from empty values |
| `Channel` description and uploads playlist ID | Sufficient for description plus sampled-upload representations |
| `PublicReader` synchronous methods | Compatible; discovery retrieval uses this narrow interface |
| Search/upload methods return IDs | Compatible; callers fetch metadata before creating text documents |
| Missing requested IDs in `Collected.unavailable_ids` | Caller must map an unavailable seed to the appropriate error and omit unavailable candidates |
| Coverage and account context | Stay outside the pure scorer and remain the feature owner's responsibility |
| Separate video/channel searches | Both are implemented; channel sampling is defined in the channel discovery guide |
| Channel statistics | Not required for this initial metadata method |

## Integration and human review

- **All:** The implemented signature, scored/unscored distinction, duplicate policy and ordering are exercised by the combined suite. Human review is recorded separately; passing tests are not a reviewer signature.
- **Srijan:** Recommendations now use caller-built profiles through this interface. Any future weighted-vector interface requires coordination.
- **Aditya:** Session 8 exercises topic and resolved-seed input after playlist eligibility filtering. The offline selector uses lexical overlap and rank. Relevance calibration remains open. [Playlist integration tests](../tests/playlists/test_discovery_integration.py)
- **Kkshiteej:** Both fake and real providers are integrated. Public live evidence is linked below; cross-process quota coordination remains a separate infrastructure constraint.

Public discovery live verification is recorded in the [2 December evidence](evidence/live-public-2026-12-02.md); this algorithm contract does not turn those observations into a universal quality or latency guarantee. Algorithm tests are in `tests/discovery/test_similarity.py`; reproduce the informational timing check with `uv run python scripts/benchmark_discovery.py`. The current handoff records the latest increment's verification; earlier Session 2 measurements remain in Git history.
