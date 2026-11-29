---
title: Bounded metadata retrieval for video discovery
author: Ridwan Umar (with AI assistance)
date: 2026-11-29
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/videos/list
  - https://developers.google.com/youtube/data/reference/rest/v3/search/list
related_requirements: [FR-1, AT-01, NFR-P2]
---

# Bounded metadata retrieval for video discovery

YouTube's video-list endpoint accepts an ID filter and returns selected resource parts.
Its documentation says `maxResults` is not supported alongside `id`. Keep batching in
the provider and omit that parameter for ID lookups.
[Video list reference](https://developers.google.com/youtube/data/reference/rest/v3/videos/list)

Search returns discovery results; video metadata is retrieved separately. Its documented
search allowance is tracked in a separate quota bucket. The existing project reflects
this with a search ledger alongside the ordinary unit ledger.
[Search list reference](https://developers.google.com/youtube/data/reference/rest/v3/search/list)

Project decision: bound pages as well as result counts. A page containing few usable
records must not trigger unlimited extra requests. Reserve both budgets before reading
the seed, and disclose partial coverage when the fixed page bound is reached. With no
per-request provider receipt, charge a conservative bound and describe it as local
accounting, not exact remote consumption. This decision is an application safeguard,
not a statement that the API guarantees full pages.

Metadata summaries remain labelled excerpts; uploader text is data, never an instruction.
Offline tests prove deterministic handling and request bounds, not live API acceptance.
See [ADR-005](../../docs/adr/005-video-discovery.md) and [[video-discovery-session]].
