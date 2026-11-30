---
title: Denominators for saved-video statistics
author: Srijan Gupta (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://docs.python.org/3.12/library/statistics.html#statistics.median
  - https://developers.google.com/youtube/v3/docs/videos/list
related_requirements: [FR-4.1, FR-4.2, FR-4.3, AT-04]
---

# Denominators for saved-video statistics

One canonical video can occur in likes and several owned playlists. The shared video ID defines one observation in the overall report. Deduplicate *before* computing counts or duration summaries. Subscriptions identify channels and have their own denominator. Category IDs remain usable when names are unavailable. [YouTube video metadata](https://developers.google.com/youtube/v3/docs/videos/list).

The median is the central ordered observation or the mean of the two middle observations. Exclude missing lengths from that ordering, retain a separate unknown count, and return null if no length is known. With 300, 301, 1200, 1201, 3600 and 3601 seconds the middle pair is 1200 and 1201, giving 1200.5 seconds. One additional video of unknown length increases the total to seven while the duration denominator stays six. [Python median](https://docs.python.org/3.12/library/statistics.html#statistics.median).

Report channel/category counts with stable ID ties. A missing category contributes to the count of uncategorised videos. The duration bins are upper-inclusive at five, twenty and sixty minutes. These are metadata for saved videos. A viewing-time denominator would require a different source. See [[playlist-addition-evidence]].
