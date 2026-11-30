---
title: Application languages are not evidence of spoken audio
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/i18nLanguages/list
related_requirements: [FR-5]
accessed: 2026-11-30
source_publisher: Google for Developers / YouTube
ingestion_run: ING-2026-11-30-07
---

# Application languages are not evidence of spoken audio

**Question/context:** Can the supported application-language catalogue verify a video's spoken language?

**Provenance:** Read the official web reference, section "I18nLanguages: list; Description and Parameters",
on 30 November 2026. Original publication date not established.

## Source findings

The endpoint lists languages supported by the YouTube website's application interface. Its `hl` option controls the language of text returned in the response.
[Official reference](https://developers.google.com/youtube/data/reference/rest/v3/i18nLanguages/list)

## Project implications and limits

Project inference: a UI-language catalogue cannot establish the spoken language of a particular video. Keep that distinction when explaining strict playlist language constraints. Reading this catalogue does not prove that a candidate satisfies the existing audio-metadata rule.

## Connections

[[playlist-audio-language]] describes the separate spoken-language matching rule.

