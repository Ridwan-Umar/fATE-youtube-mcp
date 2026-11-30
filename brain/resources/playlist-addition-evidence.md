---
title: Dating a currently saved playlist item
author: Srijan Gupta (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/v3/docs/playlistItems
  - https://developers.google.com/youtube/v3/docs/videos/list
related_requirements: [FR-4.4, FR-4.5, FR-4.6, AT-04, SK-2, SK-3]
---

# Dating a currently saved playlist item

A playlist item's `snippet.publishedAt` dates the addition to that playlist. Its `contentDetails.videoPublishedAt` dates the video's publication. The shared provider maps the former to `PlaylistItem.added_at`. The liked-video listing supplies membership through `myRating=like` and cannot date that rating. Keep the collection timestamp for coverage. [Playlist item fields](https://developers.google.com/youtube/v3/docs/playlistItems#properties) and [videos.list](https://developers.google.com/youtube/v3/docs/videos/list#myRating).

For FR-4 a video added to two playlists during January contributes one observed video for January. An addition of the same ID in February contributes one to February. Losing either playlist item later changes the historical evidence that can be observed now. Report both denominators and withhold a delta if either interval lacks a dated eligible addition. Persisting observations would require a separate consent and retention decision. See [[saved-video-statistics]].
