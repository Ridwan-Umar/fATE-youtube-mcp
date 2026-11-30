---
title: Selecting response parts and nested fields
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/data/getting-started
related_requirements: [FR-1, FR-2, NFR-P2]
accessed: 2026-11-30
source_publisher: Google for Developers / YouTube
ingestion_run: ING-2026-11-30-01
---

# Selecting response parts and nested fields

**Question/context:** How can discovery request only the metadata it needs?

**Provenance:** Read the official web reference, section "Partial resources; How to use the part and fields parameters",
on 30 November 2026. Original publication date not established.

## Source findings

The `part` parameter selects resource property groups. The `fields` parameter further narrows the response within those requested parts. Google describes partial responses as a way to reduce unnecessary transfer, parsing and storage.
[Official reference](https://developers.google.com/youtube/data/getting-started)

## Project implications and limits

Design implication: choose requested parts deliberately and preserve any fields needed for coverage and pagination when narrowing responses. This is a response-shape decision; it is not evidence that our provider currently uses every available optimisation or that a smaller response eliminates quota cost.

## Connections

[[video-metadata-retrieval]] provides the existing bounded retrieval decision; this note adds response projection.

