---
title: Category identifiers and localised category labels
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/videoCategories/list
related_requirements: [FR-3, FR-4]
accessed: 2026-11-30
source_publisher: Google for Developers / YouTube
ingestion_run: ING-2026-11-30-04
---

# Category identifiers and localised category labels

**Question/context:** How should category identity be distinguished from a displayed category label?

**Provenance:** Read the official web reference, section "VideoCategories: list; Parameters",
on 30 November 2026. Original publication date not established.

## Source findings

Category lookup accepts exactly one filter: category IDs or a country `regionCode`. The optional `hl` parameter selects the language of response text; `part` is `snippet` for this method.
[Official reference](https://developers.google.com/youtube/data/reference/rest/v3/videoCategories/list)

## Project implications and limits

Design implication: retain category IDs as identifiers and describe labels as localised display values. A region-specific category catalogue is not proof of a viewer's interests. This note suggests how a future label lookup could work; it does not claim that such a lookup has been implemented.

## Connections

[[saved-video-statistics]] defines the currently counted category population and unknown values.

