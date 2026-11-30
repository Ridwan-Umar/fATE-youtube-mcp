---
title: Weighting metadata in saved-interest profiles
author: Srijan Gupta (with AI assistance)
date: 2026-11-30
type: research
source:
  - https://developers.google.com/youtube/v3/docs/videos/list
  - ../../docs/discovery-scoring-contract.md
related_requirements: [FR-3.1, FR-3.2, FR-3.3, FR-3.4, FR-3.5, AT-03]
---

# Weighting metadata in saved-interest profiles

The API exposes liked video metadata including titles, descriptions and category IDs. A subscription supplies channel evidence. Assigning synthetic liked uploads to that channel would count interests the user never saved. Each usable video contributes its text once across sources, and each channel contributes its supplied name and description once. Duplicate words within genuine metadata still influence lexical ranking. [videos.list fields](https://developers.google.com/youtube/v3/docs/videos/list) and [scoring contract](../../docs/discovery-scoring-contract.md).

A single concatenated profile can be used locally for ranking while candidate search uses a much smaller public query. Count predefined vocabulary matches in the profile and issue only the corresponding broad label. In a tie the alphabetically first label wins. Without a match ask for a topic. This policy discloses a broad interest to the search provider while keeping raw profile text local. Coverage and reasons let the user inspect the result. See [[metadata-ranking-interpretation]].
