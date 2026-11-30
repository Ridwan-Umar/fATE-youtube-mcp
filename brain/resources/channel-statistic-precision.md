---
title: Limits of public channel counts
author: Ridwan Umar (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/data/reference/rest/v3/channels
related_requirements: [FR-2, FR-4]
accessed: 2026-11-30
source_publisher: Google for Developers / YouTube
ingestion_run: ING-2026-11-30-05
---

# Limits of public channel counts

**Question/context:** Are displayed subscriber and uploaded-video counts exact, complete popularity measures?

**Provenance:** Read the official web reference, section "Properties: statistics.subscriberCount, hiddenSubscriberCount and videoCount",
on 30 November 2026. Original publication date not established.

## Source findings

The documented subscriber count is rounded down to three significant figures, with a separate visibility indicator. The channel's video count covers public uploads only, including when the requesting user owns the channel.
[Official reference](https://developers.google.com/youtube/data/reference/rest/v3/channels)

## Project implications and limits

Project implication: do not call these values an exact audience measurement or a complete upload inventory. They cannot establish teaching quality. The existing channel-scoring design excludes popularity; these field limitations reinforce that choice without adding a new scoring feature.

## Connections

[[channel-references-and-sampling]] records bounded upload sampling and the decision against popularity scoring.

