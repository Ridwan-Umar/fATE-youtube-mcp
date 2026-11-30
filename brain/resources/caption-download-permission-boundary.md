---
title: Why public metadata does not imply transcript access
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/captions/download
related_requirements: [FR-1, SK-5]
accessed: 2026-11-30
source_publisher: Google for Developers / YouTube
ingestion_run: ING-2026-11-30-03
---

# Why public metadata does not imply transcript access

**Question/context:** Can a public video URL alone authorise downloading its captions?

**Provenance:** Read the official web reference, section "Captions: download; Authorization and Errors",
on 30 November 2026. Original publication date not established.

## Source findings

The caption-download method requires permission to edit the video, in addition to an authorised request. The reference lists insufficient permissions as a possible 403 failure. A caption track identifier is the download input.
[Official reference](https://developers.google.com/youtube/data/reference/rest/v3/captions/download)

## Project implications and limits

Project implication: continue describing our summary as metadata-based. A public URL is not permission to retrieve captions through this endpoint. This note supports the SRS scope boundary; no caption download or authenticated YouTube call was attempted during ingestion.

## Connections

[[video-discovery-session]] records the implemented metadata summary and its offline evidence.

