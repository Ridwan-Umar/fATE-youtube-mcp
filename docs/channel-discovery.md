# Similar-channel discovery

Ridwan — Person 2, Session 16, 29 November 2026; status updated 4 December.
Covers FR-2 and AT-02, with [public live evidence](evidence/live-public-2026-12-02.md).
Final human/client/reference-hardware acceptance is tracked in [Person 2 submission](person-2-submission.md).

## Entry points and reference parsing

`ChannelDiscoveryService(provider, ledger, search_ledger).find_similar_channels(reference,
limit=20, max_candidates=20, sample_size=3)` returns `SimilarChannels`.
The standard server registers the read-only MCP tool `find_similar_channels` alongside the
two video tools when a provider is configured. Without credentials, resources remain
available and no discovery tool is registered. No account argument, OAuth collection,
scraping, arbitrary URL request or write is part of this service.

```json
{"name":"find_similar_channels","arguments":{"reference":"@your-channel","limit":5,"max_candidates":10,"sample_size":3}}
```

Supported forms: canonical `UC` plus 22 ASCII letters/digits/underscore/hyphen; `@handle`;
HTTP(S) `/channel/ID` and `/@handle` URLs on `youtube.com`, `www.youtube.com`,
`m.youtube.com` or `music.youtube.com`. Common channel tabs (`videos`, `shorts`, `streams`,
`featured`, `playlists`, `community`, `about`) and a single trailing slash are accepted.
Query parameters/fragments do not choose a different channel. URL paths are decoded once.
Credentials, ports, lookalike hosts, encoded path separators within handles and unsupported
paths are rejected. Legacy `/c/` or `/user/` URLs produce guidance to supply a handle/ID.

Handles retain case and Unicode. Local validation screens syntax (letters/marks/numbers,
internal separators, 1–30 characters); the API decides existence and eligibility. This
does not reproduce YouTube's full language-specific handle policy. Handles are resolved
through `get_channel_by_handle`, then read by canonical ID using the same path as ID input.
Equivalent forms therefore use the same channel metadata and sampling workflow.

## Sampling and ranking contract

- At most 20 candidate channels and 20 returned results. These are explicit fan-out bounds,
  not a claim that every eligible YouTube channel was searched.
- `sample_size` is 1–10 raw upload rows per channel, default 3. Validate
  `(max_candidates + 1) * sample_size <= 100` before any read. The extra channel is the seed.
  Defaults therefore allow at most 63 upload rows; 9 candidates × 10 plus seed × 10 permits 100.
- Request the first bounded rows in the provider's uploads-playlist order. Preserve this
  order as evidence, deduplicate before lookup and never refill missing/duplicate/unavailable
  rows. No random sampling or unsupported assumption about publication timestamps occurs.
- Only sampled videos whose `channel_id` matches the channel may contribute. Foreign-channel
  metadata is a provider contract error. Missing uploads or `unavailable_item` during sample
  reads yields a disclosed description-only profile; quota/access/rate errors propagate.
- Score the channel description plus each sampled video's title, description and tags.
  Normalize whitespace, concatenate video documents in canonical ID order and reuse the
  stateless TF-IDF scorer. Channel names and subscriber/popularity statistics are not evidence.
  A channel name alone cannot produce a similarity result.
- Derive the search query from the first six distinct topical tokens (200 characters at
  most) of the seed document, skipping numeric-only tokens and a small list of English
  function words; if none remain, the first tokens are used. A live check on 2 December 2026
  showed the earlier 12-token rule returning 2 channel IDs where this rule returned 5. This is
  deterministic lexical candidate generation; full available text is used for scoring. The seed and duplicate channel IDs are excluded before candidate sampling.
- Return only positive cosine matches; exact ties use channel ID. A seed without usable
  description/upload text raises `insufficient_data` before search. Empty candidate profiles
  remain unscored; zero overlap is counted separately. Neither is fabricated relevance.

Output includes canonical channel IDs, names, links, scores/reasons, sampled video IDs,
seed/candidate profiles, raw/requested/excluded/unavailable/unresolved IDs, sample errors,
coverage, candidate/result/scored/unscored counts and total usable sampled-video count.
Inspect `listed_ids` and `requested_sample_size` separately from usable samples. Different
channels may have different amounts of evidence. Unknown video fields remain `null` or
their existing unknown enum value. Search/metadata unavailability is distinguished from
successful empty results, unusable text and no positive overlap.

Scores describe this evaluated corpus, not global channel similarity or teaching quality.
Long descriptions and repeated terms can influence TF-IDF; there is no separate field
weighting or calibrated threshold. Lexical ranking can miss synonyms and multilingual matches.
See [ADR-006](adr/006-channel-discovery.md) and [scoring contract](discovery-scoring-contract.md).

## Quota, time and runtime integration

Reserve both runtime budgets before even resolving a handle. For `C` candidates the worst-case
unit plan is two channel lookups, `C+1` uploads-list calls and `C+1` video lookups; handle
input adds one resolution call. Search reserves one call in its separate ledger.
At defaults this holds 44 ordinary units (45 with a handle) and one search call using current
configured costs. Every operation fits one page under the validated limits.

Charge a method immediately before invoking it and release unused operations on every exit.
Cache hits may be conservatively charged because provider receipts are unavailable. This is
local budget accounting, not exact remote usage. No retry/refill is added. Shared ledgers
coordinate threads, and since 4 December stored reservations also coordinate separate
server processes that share one data directory
([quota persistence](provider-writes-and-quota.md#persistence-and-daily-reset)).

A request-local monotonic deadline uses the shared 60-second setting. Before each read, leave
room for the shared 10-second API attempt; check elapsed time after reads and scoring. Expiry
raises `rate_limited` with smaller-request guidance and releases unspent quota. This is
cooperative enforcement: a provider that ignores its timeout cannot be forcibly interrupted
by this synchronous feature wrapper. It is not a substitute for final live timing evidence.

Shared provider/model/error/configuration interfaces are unchanged. The only runtime wiring
change registers the new adapter in `server.py`; Kkshiteej should review that integration.
Existing video adapters and scorer semantics remain unchanged.

## Offline verification and remaining work

```text
uv run --locked pytest tests/discovery tests/providers/test_youtube_provider.py
uv run --locked python examples/discover_fixture_channels.py
uv run --locked python scripts/check_repository.py
```

Fixtures contain deliberately synthetic IDs. Tests cover equivalent references, expected
rank/ties, seed/duplicate exclusion, empty channels, missing descriptions/tags/uploads,
partial coverage, raw-sample/global caps, incorrect provider/scorer responses, quota refusal
before resolution, concurrent requests, deadline stops and actual MCP error/result handling.
A scripted Google-client test follows handle resolution through uploads, metadata and ranking.
The example is included in CI; no live credentials are used.

Person 2 has completed `brain-ingest`, its template, ten actual sourced outputs and
evaluations. Public live discovery evidence is recorded separately. The final
client/reference-hardware requirements must not be inferred from fixture tests. See [Person 2 evidence](evidence/ridwan-discovery.md) and the
[current handoff](workflow-session-14-handoff-kkshiteej.md).
