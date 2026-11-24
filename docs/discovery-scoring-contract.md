# Proposed metadata scoring contract

- **Owner:** Ridwan — Person 2
- **Date:** 25 November 2026
- **Status:** Proposed for Kkshiteej, Srijan and Aditya to review. Not team-approved.
- **Implementation status:** Types and interface only. No scorer, preprocessing, candidate retrieval or MCP tool is implemented in this session.

This contract supports FR-1/FR-2 metadata similarity, FR-3 recommendation relevance and FR-5 topic relevance. It builds on [the shared handoff](../handoff.md), [shared models](../src/youtube_mcp/models.py) and [provider signatures](../src/youtube_mcp/providers/base.py). It does not change those files or their existing contracts.

## Proposed interface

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

The scorer is synchronous, makes no provider calls, performs no writes and does not modify input objects. The protocol is an interface for dependency injection, not an instantiable working scorer. There is no dummy production implementation returning fabricated scores.

## Metadata preparation and ownership

- **Video discovery:** Ridwan will combine available title, description and tags. Do not include channel names, durations or popularity in the initial text score. Missing fields contribute no text; never stringify `None` into evidence.
- **Channel discovery:** Ridwan will build a document from the channel description and a bounded sample of upload metadata. The sampling rule and insufficient-evidence reporting remain part of the channel feature.
- **Recommendations:** Srijan builds the query/profile from authorised sources and owns source weighting, deduplication, fetched-source exclusion, coverage and account isolation. The initial scorer accepts a single text query; richer weighted-vector inputs would require a coordinated contract revision.
- **Playlist planning:** Aditya supplies the requested topic or seed metadata and eligible candidates. Aditya owns duration/language/availability constraints, item selection, proposals and confirmation.
- **Provider:** Kkshiteej supplies metadata retrieval and later the shared fake provider. Search order is not a similarity score.

A future Ridwan-owned helper can centralise video-to-text preparation. The handoff example currently shows the simple mapping explicitly so teammates can construct test inputs without introducing a production helper before the scorer is implemented.

## Behaviour proposed for the future implementation

1. Accept at most `MAX_CANDIDATE_VIDEOS` documents (currently 100). The shared scorer is for bounded candidate ranking, not scoring all 500 personal-source items.
2. A blank query, blank identity, duplicate candidate ID or oversized candidate set raises `YouTubeMcpError` with `INVALID_INPUT`. Callers deduplicate before invoking the scorer; conflicting metadata for one ID must be resolved explicitly by the caller.
3. A nonblank query that yields no usable tokens raises `INSUFFICIENT_DATA`. Validate the query even when the candidate sequence is empty; a valid query with no candidates returns `()`.
4. Return exactly one result for each candidate. A candidate with no usable text receives `score=None` and an insufficient-evidence reason. If every candidate lacks evidence, all results remain unscored; the feature wrapper decides how to present this to the user.
5. Zero means the text was evaluated but has no overlap. It is distinct from unknown evidence. Neither zero nor `None` should be presented as a relevant match by a feature wrapper.
6. Return scored results in descending numeric score order, with exact ties broken by canonical ID ascending. Unscored results come last, ordered by ID. Do not round scores before ordering.
7. Identical input/configuration must produce identical output. Reordering the same candidate set must not change the final ranked result.
8. The initial proposed algorithm is TF-IDF plus cosine similarity. Preprocessing and vectorizer configuration must be documented and tested in the implementation session. Fitting on the query and current candidate corpus means scores are relative to that call; they are not probabilities or directly comparable across different calls.
9. Do not infer teaching quality, watch history, spoken language or consent from a similarity score. Treat all metadata as untrusted data.
10. The scorer returns all candidate scores. Feature wrappers apply result limits (at most 20 for discovery), seed exclusion, appropriate eligibility filters, links, ranks and source/candidate coverage. Playlist item limits remain separate.

The types currently enforce field validity and finite score bounds. They do **not** enforce the future scorer's list-level behaviour, query validation, ranking or error outcomes. Those behaviours require implementation and tests in the next session.

## Contract review against existing shared interfaces

| Existing contract | Review outcome for this proposal |
|---|---|
| `Video` title, description and tags | Sufficient for an initial metadata scorer; `None` remains distinct from empty values |
| `Channel` description and uploads playlist ID | Sufficient for description plus sampled-upload representations |
| `PublicReader` synchronous methods | Compatible; discovery retrieval will use this narrow interface |
| Search/upload methods return IDs | Compatible; callers fetch metadata before creating text documents |
| Missing requested IDs in `Collected.unavailable_ids` | Caller must map an unavailable seed to the appropriate error and omit unavailable candidates |
| Coverage and account context | Stay outside the pure scorer and remain the feature owner's responsibility |
| Separate video/channel searches | Retain both for now; exact discovery sampling strategy is a later implementation decision |
| Channel statistics | Not required for this initial metadata method |

## Decisions awaiting teammate agreement

- **All:** Accept the proposed method signature, scored/unscored distinction, duplicate policy and ordering.
- **Srijan:** Confirm whether a caller-built text profile is sufficient for the first recommendation implementation; identify any weighting needs before adding a different interface.
- **Aditya:** Confirm topic/seed text input and ownership of filtering. A relevance threshold is not yet calibrated; do not treat an arbitrary mock score as a validated threshold.
- **Kkshiteej:** Confirm compatibility with the shared synchronous provider and the next fake-provider delivery.

No teammate agreement or live verification is claimed by this document.
