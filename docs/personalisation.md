# Offline personalisation increment

Owner: Srijan (Person 3), 25 November 2026, with AI assistance.
This session implements the bounded task in Ridwan's Session 2 handoff, not all
of Person 3's seven-day work. Shared contracts and dependencies are unchanged.

## Source and profile contract

`SourceSnapshot` contains already collected likes (`Video`), subscriptions
(`Channel`) and playlist videos (`Video`), an opaque account ID, unavailable
video IDs, source coverage and a timezone-aware collection timestamp. An empty
source means successfully collected with zero entries; a missing/failed source
must be explicitly listed in `unavailable_sources`. Partially collected sources
use `truncated_sources`. No collection timestamp is a like or watch timestamp.

`build_profile(account, snapshot)` requires authorised access and matching
account ownership. It makes no provider calls and keeps no cache or global
personal state. The eventual trusted provider adapter must establish ownership;
caller-supplied account strings are not authentication or proof of consent.

The text budget consumes at most 500 input entries in this fixed priority:
likes, subscriptions, playlists. Duplicates and unavailable entries consume
budget too, so this cannot hide overcollection by deduplicating first. Sources
with omitted entries are marked truncated. This offline safeguard does not
replace the future collector's obligation to bound actual provider requests.

Each unique available video contributes title, description and tags once through
Ridwan's `video_to_document`. Likes take precedence over playlist metadata; the
first record wins within a source. Each unique subscription contributes its
actual channel name and description once. There are no invented upload videos,
category names, recency boosts, duration weights or explicit source multipliers.
Longer metadata and repeated words can have greater lexical influence. Category
IDs suffice for this increment; future category reports can label raw IDs until
an agreed name mapping exists.

Coverage counts unique usable IDs **within each accepted source**. A video in
both likes and playlists appears in both source counts but only once in profile
text and `unique_video_count`; never sum source counts as a unique-video total.
Subscriptions have a separate count. Missing descriptions/tags are counted on
unique accepted records; empty fields differ from `None`. No unavailable record
contributes text. All fetched source video IDs, including entries beyond the
profile budget, remain excluded from future recommendations. Explicit unavailable
IDs override conflicting metadata. Text is ordered by ID after deduplication.

Blank profiles offer seed/topic guidance. Metadata remains untrusted data, never
instructions or permission to perform writes. Saved interests are not watch history.
