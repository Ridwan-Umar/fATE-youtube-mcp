# ADR-005: Video discovery from bounded metadata reads

- Owner: Ridwan, Person 2, with AI assistance
- Date: 29 November 2026
- Status: Implemented on main; public live evidence recorded on 2 December; final human acceptance remains open.
- Requirements: FR-1, AT-01, metadata-summary portion of SK-5
- Research: [Bounded metadata retrieval](../../brain/resources/video-metadata-retrieval.md)

## Decision

Use an extractive metadata summary and the existing deterministic TF-IDF scorer.
Select search terms from title, then tags, then description; rank using full available
metadata. Candidate generation and scoring remain separate. Return only positive matches,
with explicit zero-overlap/unscorable counts and coverage.

Reserve the whole public read plan before the seed lookup. Reuse the runtime's ledgers,
with no account parameter or personal reads. Cap the provider's page loop so sparse pages
cannot invalidate the reservation. Charge conservatively at method boundaries until the
provider offers request receipts. Do not retry or refill implicitly.

Expose two read-only MCP adapters with structured errors and untrusted-metadata guidance.
Keep server registration conditional on a configured provider. Do not change shared models
or provider signatures, or enable playlist writes.

## Consequences

The workflow is reproducible offline, preserves missing values and makes no transcript or
quality claims. Lexical search and positive overlap can miss semantically related videos.
Sparse pages can yield fewer results, while cache hits/early failures may overcount local
quota use. Public API verification is recorded in the [live evidence](../evidence/live-public-2026-12-02.md).
Real-client behaviour, shared multi-process quota reservations and final reference-hardware
timing criteria remain separate acceptance concerns. Shared provider/server changes need Kkshiteej's
review. Detailed contracts and tests are in [video discovery](../video-discovery.md).
