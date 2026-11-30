---
title: Embedding permission and privacy are different metadata
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/videos
related_requirements: [FR-1, FR-5]
accessed: 2026-11-30
source_publisher: Google for Developers / YouTube
ingestion_run: ING-2026-11-30-06
---

# Embedding permission and privacy are different metadata

**Question/context:** Does an embeddable flag guarantee playback everywhere?

**Provenance:** Read the official web reference, section "Properties: status.privacyStatus and status.embeddable",
on 30 November 2026. Original publication date not established.

## Source findings

The video resource has separate privacy and embedding fields. `status.embeddable` describes whether embedding is allowed. The reference warns that platform policies or third-party claims can still prevent playback in embedded players.
[Official reference](https://developers.google.com/youtube/data/reference/rest/v3/videos)

## Project implications and limits

Design implication: report the metadata that was observed without promising universal playback. An availability filter and successful metadata read cannot prove playback in every client or location. This is a limitation to explain in a demo, not a request to expand the project into a player or playback probe.

## Connections

[[playlist-creation-orchestration-session]] distinguishes recorded API outcomes from remaining real-client checks.

