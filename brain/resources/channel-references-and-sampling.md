---
title: Channel references and bounded upload sampling
author: Ridwan Umar (with AI assistance)
date: 2026-11-29
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/channels/list
  - https://developers.google.com/youtube/data/reference/rest/v3/channels
  - https://support.google.com/youtube/answer/11585688?hl=en
related_requirements: [FR-2.1, FR-2.2, FR-2.4, AT-02]
---

# Channel references and bounded upload sampling

The official channel-list API supports lookup by channel ID or handle. Resolve a handle
to a canonical ID before using shared discovery logic; do not guess an ID from a display
name. [API reference](https://developers.google.com/youtube/data/reference/rest/v3/channels/list)

Handles are distinct from channel names, can use non-ASCII scripts and have language-specific
length rules. Our parser preserves Unicode/case and performs syntax screening only; the API
decides whether a supplied handle exists. Unsupported legacy URLs ask for a current handle/ID.
[Handle guidance](https://support.google.com/youtube/answer/11585688?hl=en)

The channel resource exposes its uploads playlist through related playlists. Use that ID
instead of constructing one from the channel ID.
[Channel resource](https://developers.google.com/youtube/data/reference/rest/v3/channels)

Project decision: take the first bounded upload rows in provider order, then deduplicate
without refill. State requested and usable sample sizes separately. Across seed and
candidates, reserve at most 100 upload rows. Missing descriptions/uploads remain missing;
no subscriber-count proxy for educational quality is introduced. This sampling rule is
our design choice and does not establish that the sample represents all channel content.

Related: [[metadata-ranking-interpretation]], [[channel-discovery-session]], and
[ADR-006](../../docs/adr/006-channel-discovery.md).
