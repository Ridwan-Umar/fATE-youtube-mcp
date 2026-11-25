# Personal-source fixtures

Srijan's first recommendation increment uses two entirely synthetic accounts.
These are metadata snapshots, not API responses or a shared fake provider.

Account A has one like, two playlist entries (one repeats the like), and one
subscription. The expected unique-video count is **2**. Its playlist source is
truncated and `a-deleted` is unavailable. Account B has one like and one
subscription, with an unavailable playlist source: **1** unique video.

The coding candidate should match A; the bread candidate should match B. Blank
metadata and a deleted candidate exercise insufficient evidence and exclusion.
Subscription channel names/descriptions contribute separately from saved videos.
The timestamp is collection time, not watch time or like time.
