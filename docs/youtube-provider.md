# Real YouTube provider

- **Owner:** Kkshiteej — Person 1, with AI assistance; human review remains required.
- **Date:** 29 November 2026
- **Status:** Implemented and tested against scripted Google responses (offline). **No live
  request has been made yet.** Field mappings follow Google's reference pages; live
  behaviour, propagation timing and actual error bodies are unverified.

[providers/youtube.py](../src/youtube_mcp/providers/youtube.py) ·
[providers/cached.py](../src/youtube_mcp/providers/cached.py) ·
tests: `tests/providers/test_youtube_provider.py`, `tests/providers/test_cached_provider.py`

`YouTubeApiProvider` is a complete `YouTubeProvider`. It gets Google service objects from a
`ServiceSource`: `GoogleServices` in production (API key for public reads, OAuth for
personal work), scripted doubles in tests.

## Methods and API calls

| Provider method | API call | Notes |
|---|---|---|
| `get_videos` | `videos.list part=snippet,contentDetails,status id=…` | Batches of 50 IDs; request order kept; duplicates removed |
| `get_channels` | `channels.list part=snippet,contentDetails id=…` | Batches of 50 |
| `get_channel_by_handle` | `channels.list forHandle=@…` | No match → `UNAVAILABLE_ITEM` |
| `search_video_ids` / `search_channel_ids` | `search.list part=id type=video/channel` | Pages of 50 up to `max_results` (≤100) |
| `list_upload_video_ids` | `playlistItems.list part=contentDetails` | Pages |
| `list_liked_videos` | `videos.list myRating=like` | Read scope |
| `list_subscribed_channel_ids` | `subscriptions.list mine=true` | Read scope |
| `list_playlists` | `playlists.list part=snippet mine=true` | Returns the exact `description` (proposal marker) |
| `list_playlist_items` | `playlistItems.list part=snippet,contentDetails` | `added_at` = item `snippet.publishedAt` |
| `create_playlist` | `playlists.insert part=snippet,status` | Write scope; charges `create_playlist` |
| `insert_playlist_item` | `playlistItems.insert part=snippet` | Write scope; charges `insert_playlist_item` |

Order of steps, as in the fake: **access state → input → (writes) reservation check →
credentials → charge → exactly one request**. Unauthorised or invalid calls make no request
and load no credentials. Requests run with `num_retries=0`.

## Conversion

Session 14 bounds all paged reads to `ceil(max_results / 50)` requests and stops repeated
page tokens. Sparse or malformed pages can therefore produce fewer items and truncated
coverage; no implicit refill exceeds the workflow plan. Video ID lookups omit `maxResults`,
which Google does not support with `id`. See [discovery accounting](video-discovery.md).

### Metadata mapping

| Field | Source | Missing value |
|---|---|---|
| `duration_seconds` | ISO 8601 `contentDetails.duration` | `None` for absent, unparseable or zero (`P0D` for live) |
| `declared_audio_language` | `snippet.defaultAudioLanguage` | `None`; never inferred |
| `description`, `category_id` | snippet | Empty string → `None` |
| `tags` | `snippet.tags` | `None` when the key is absent |
| `availability` | `status.uploadStatus` | `processed` → available; `deleted`/`failed`/`rejected` → unavailable (listed in `unavailable_ids`); else unknown |
| `live_status` | `snippet.liveBroadcastContent` | `none`/`live`/`upcoming`, else unknown |
| `PlaylistRef.description` | playlist `snippet.description` | Kept exactly, including `""`; `None` only if absent |

Coverage counts missing optional fields, including `playlist_description`. A listing is
`truncated` when more items exist than were returned.

## Error mapping

Reasons and statuses from [YouTube API errors](https://developers.google.com/youtube/v3/docs/errors).
Only the category, our own message, the reason name and recovery text reach the model.

| Response | Category |
|---|---|
| `quotaExceeded`, `dailyLimitExceeded` | `quota_exceeded` |
| `rateLimitExceeded`, `userRateLimitExceeded`, HTTP 429 | `rate_limited` |
| `insufficientPermissions` | `insufficient_scope` |
| `youtubeSignupRequired`; `channelNotFound` with 403 | `channel_required` |
| other 401 | `expired_access` |
| 404 | `unavailable_item` |
| other 403 | `authorisation_required` |
| other 4xx | `invalid_input` |
| 5xx, timeout, connection error on a read | `rate_limited` (retryable by `retry_safe_read`) |

Writes return instead of raising once the request is made: 4xx → `failed` with the mapped
error; 5xx, timeout, connection loss, or an answer without an ID → `uncertain`.

## Caching

`CachedProvider` wraps the real provider in the default runtime:

- `get_videos`, `get_channels`: per ID, public scope. Only usable items are cached.
- `list_liked_videos`, `list_subscribed_channel_ids`: per account and limit; a hit is
  returned only while the context is authorised.
- **Never cached:** `list_playlists`, `list_playlist_items` (write reconciliation needs fresh
  reads), searches, uploads, handles, writes.

## Not yet verified live

- Actual responses for each call, including partial `items` and error bodies.
- Read-after-write timing for created playlists and items.
- Whether YouTube charges failed requests (assumed yes; Google says every request costs ≥1).
- Thread-safety and latency of building one service per call.
