# Playlist selection previews

`select_playlist(request, candidates)` returns the ordered videos that fit a topic,
duration budget and optional spoken language. It evaluates supplied metadata in
memory. A successful result has status `preview`. Account binding, saved proposals
and YouTube creation belong to later sessions.

Run the shared fixture from the repository root.

```console
uv run --locked python examples/preview_playlist_fixture.py
```

For “Python loops, up to 40 minutes, at most 20 minutes per video, English audio,”
the fixture selects `fATEvid0002` followed by `fATEvid0003`. Each is 1,200 seconds.
The preview reports 2,400 seconds total, zero unused seconds and `video_too_long`
for the 1,500-second lesson. [Runnable example](../examples/preview_playlist_fixture.py)

## Inputs

Construct a [PlaylistConstraints](../src/youtube_mcp/playlists/constraints.py)
and pass it with a sequence of shared [Video](../src/youtube_mcp/models.py) records.

| Input | Rule |
|---|---|
| `topic`, `seed` | Supply a nonblank topic or a resolved seed with descriptive metadata. An explicit topic takes precedence. A supplied seed ID is excluded from the selection. |
| `max_total_seconds`, `max_video_seconds` | Required positive whole seconds. The total ceiling is 86,400 seconds. |
| `min_total_seconds`, `min_video_seconds` | Optional positive lower bounds. Both ends of each supplied range are inclusive. A maximum alone is a ceiling. |
| `max_items` | From 1 to 50, default 50. Every successful preview has at least one item. |
| `audio_language` | Omit for any audio language, or supply a concrete language tag for strict matching. |
| `candidates` | Up to 100 raw rows, including duplicates. Use canonical, unpadded IDs. |

Malformed request fields raise a Pydantic validation error. Invalid candidate records
or an oversized collection raise the shared `INVALID_INPUT` error. Callers that fetch
candidates should retain search and lookup coverage so users can see how much of the
catalogue was considered. [Retrieval contract](discovery-candidates.md)

## Eligibility and topic relevance

1. Group candidates by ID. Identical copies count once. Conflicting records exclude the
   entire ID so reversing the input order cannot change a duration or language decision.
2. Require explicit `available` and `not_live` status, known duration and compliance
   with the individual bounds. An item exceeding the entire budget also drops out here.
3. For strict audio matching, inspect only `declared_audio_language`. Tags match
   case-insensitively on whole subtags. An `en` request accepts `en-GB`. An `en-GB`
   request needs that region. The parser supports two- or three-letter primary tags
   with optional script, region and variants. Missing, unsupported or indeterminate
   declarations fail strict selection. Uploader metadata may be inaccurate.
   [Research note](../brain/resources/playlist-audio-language.md)
4. Score the eligible corpus with the shared TF-IDF scorer using titles, descriptions
   and tags. Require positive lexical overlap, order by the unrounded score, then
   break ties by canonical ID. A zero score and a lack of usable text have separate
   exclusion reasons. Scores describe matches in this candidate set. Incidental
   words can match, and teaching quality has not been evaluated.
   [Scoring contract](discovery-scoring-contract.md)

## Fitting the time budget

Walk the ranked list, preferring the highest remaining rank whenever taking it still
permits a valid result. With an upper bound alone, take each item that fits the
remaining time and slots. With a lower bound, precompute which second totals can be
made from the remaining videos at each slot count. Include an item only if the lower
bound is already met or the remaining choices can reach it within the ceiling.

For an exact ten minutes with videos ranked 9, 6 and 4 minutes, this selects 6 and 4.
For an upper bound of ten alone, it selects 9 and reports one minute unused. Ranking
has priority once all hard constraints hold. [Selection code](../src/youtube_mcp/playlists/selection.py)

## Reading the result

| Status | What the caller receives |
|---|---|
| `preview` | Ordered IDs, titles, individual seconds, declared audio languages, scores and matching reasons. `total_seconds` is their sum. `unused_seconds` is the maximum total minus that sum. |
| `unsatisfied_constraints` | Empty selection, exclusion reasons and guidance to supply other candidates or revise a constraint. Infeasibility applies only to the supplied candidate set. |
| `insufficient_data` | The scorer found no usable query terms. Use a more descriptive topic or seed. |

Each result includes the requested constraints. `exclusions` identifies each video
and the first applicable exclusion reason. A separate `duplicate` count records
repeated rows. The future client adapter must escape displayed metadata. The
proposal workflow must verify human confirmation against the account and version.

Run `uv run --locked pytest tests/playlists` for the constraint, ranking, range and
cross-module checks. The AT-05 integration case uses the shared read-only fake,
bounded public retrieval and the real scorer. [Integration tests](../tests/playlists/test_discovery_integration.py)

## Persisted proposals

Use [ProposalStore](../src/youtube_mcp/playlists/proposals.py) to save a nonempty
`preview` for an account. The store creates a UUID and version 1, persists the exact
selection, description, privacy and constraints in SQLite, and defaults privacy to `private`.
A version-specific server marker is appended by `provider_description` for a future creation
call. Call `get` and
`list_for_account` with the same shared AccountContext to read the proposal. A foreign
account sees the same `unavailable_item` outcome as an unknown proposal.

`revise` requires the current `expected_version`. It appends a full immutable snapshot
with the next version. A stale edit fails without changing the stored version. This
makes every earlier preview stale, so a future approval bound to it cannot authorize
the changed selection, title, description or privacy. `cancel` appends a final cancelled version.
Repeating a cancellation is safe, and later edits fail. SQLite transactions serialize
competing changes, including calls from separate store instances.

The store has no confirmed field or operation. It does not perform provider reads or
writes. A supported MCP client's human-confirmation interaction and the write
orchestration remain future work. See [ADR-004](adr/004-playlist-confirmation.md) for
the confirmation boundary and approved write-contract decisions.
