# ADR-006: Channel similarity with bounded upload evidence

- Owner: Ridwan, Person 2, with AI assistance
- Date: 29 November 2026
- Status: Implemented on main; public live verification recorded on 2 December. Human acceptance and reference-hardware verification remain open.
- Requirements: FR-2.1–FR-2.4, AT-02
- Research: [References and sampling](../../brain/resources/channel-references-and-sampling.md),
  [score interpretation](../../brain/resources/metadata-ranking-interpretation.md)

## Decision

Resolve supported references through the existing public provider, then use a canonical ID
for seed metadata and exclusions. Reject legacy URLs with actionable guidance instead of
scraping or inferring a channel from its name.

Compare channel descriptions plus the metadata of a fixed upload sample. Default to three
raw rows per channel and twenty candidates; enforce the shared 100-video cap across all
samples including the seed. Missing items do not trigger refill. Use the existing TF-IDF
scorer, return positive matches only and tie-break by canonical channel ID.

Reserve every possible read before handle/seed resolution in the existing ledgers. Keep
per-operation reads to one page and check the request-local time budget before/after reads.
Do not change shared interfaces or implement a second cache/provider layer.

## Consequences

The output makes sample size, missing data, zero overlap and unscorable channels explicit.
A description can support ranking without uploads, while name-only channels remain
insufficient evidence. Determinism applies to identical metadata, sampled rows and
configuration; it is not a global ranking of YouTube channels.

The default plan reserves more than most fixture calls consume. Cache hits are still charged
conservatively; cross-process reservations and live timing remain infrastructure concerns.
The 2 December query refinement uses six distinct topical terms with a bounded fallback;
ranking still uses the full seed document. [Live findings](../evidence/live-public-2026-12-02.md).
Bounded samples and lexical matching may miss relevant channels. No statistic, subscriber
count, transcript or educational-quality inference is used. See [contract](../channel-discovery.md).
