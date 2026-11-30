"""Bounded personal reads; no candidate search, retries, persistence or writes."""

from datetime import UTC, datetime

from youtube_mcp.config import MAX_PERSONAL_SOURCE_ITEMS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import AccountContext, Availability, Source
from youtube_mcp.personalisation.sources import SourceSnapshot, require_access
from youtube_mcp.providers.base import PersonalReader, PublicReader


def collect_sources(
    account: AccountContext, personal: PersonalReader, public: PublicReader
) -> SourceSnapshot:
    """Collect in likes/subscriptions/playlists order with one shared row budget.

    Only UNAVAILABLE_ITEM is recoverable. All other defined errors propagate.
    Playlist refs consume budget, metadata resolution does not double-count rows.
    """
    require_access(account, account.account_id)
    remaining = MAX_PERSONAL_SOURCE_ITEMS
    truncated = set()
    unavailable = set()
    missing_videos, missing_channels, missing_playlists, fetched = set(), set(), set(), set()
    timestamps = []

    def read(method, *args):
        try:
            result = method(*args)
        except YouTubeMcpError as exc:
            if exc.info.category != ErrorCategory.UNAVAILABLE_ITEM:
                raise
            return None
        timestamps.append(result.coverage.collected_at)
        return result

    def listing(source, method, *args):
        nonlocal remaining
        if not remaining:
            truncated.add(source)
            return None
        result = read(method, *args, remaining)
        if result is None or result.coverage.unavailable_sources:
            return None
        consumed = len(result.items) + len(result.unavailable_ids)
        if consumed > remaining:
            raise YouTubeMcpError(
                ErrorCategory.INVALID_INPUT,
                "Provider exceeded the requested collection limit.",
                "Correct the provider implementation before retrying.",
            )
        remaining -= consumed
        if result.coverage.truncated_sources or result.unavailable_ids:
            truncated.add(source)
        return result

    likes_result = listing(Source.LIKES, personal.list_liked_videos, account)
    likes = likes_result.items if likes_result else ()
    if likes_result is None:
        unavailable.add(Source.LIKES)
    else:
        missing_videos.update(likes_result.unavailable_ids)
    fetched.update(v.id for v in likes)
    missing_videos.update(v.id for v in likes if v.availability == Availability.UNAVAILABLE)

    subscriptions = ()
    subs = listing(Source.SUBSCRIPTIONS, personal.list_subscribed_channel_ids, account)
    if subs is None:
        if Source.SUBSCRIPTIONS not in truncated:
            unavailable.add(Source.SUBSCRIPTIONS)
    else:
        missing_channels.update(subs.unavailable_ids)
        ids = tuple(dict.fromkeys(subs.items))
        if ids:
            resolved = read(public.get_channels, ids)
            if resolved is None or resolved.coverage.unavailable_sources:
                missing_channels.update(ids)
                unavailable.add(Source.SUBSCRIPTIONS)
            else:
                subscriptions = resolved.items
                missing_channels.update(set(ids) - {c.id for c in subscriptions})
                missing_channels.update(resolved.unavailable_ids)
                if resolved.coverage.truncated_sources:
                    truncated.add(Source.SUBSCRIPTIONS)
        if missing_channels:
            truncated.add(Source.SUBSCRIPTIONS)

    playlists = []
    playlist_entries = []
    refs = listing(Source.PLAYLISTS, personal.list_playlists, account)
    if refs is None:
        if Source.PLAYLISTS not in truncated:
            unavailable.add(Source.PLAYLISTS)
    else:
        missing_playlists.update(refs.unavailable_ids)
        seen_refs = set()
        successful = 0
        for ref in refs.items:
            if ref.id in seen_refs:
                continue
            seen_refs.add(ref.id)
            if not remaining:
                truncated.add(Source.PLAYLISTS)
                break
            entries = listing(Source.PLAYLISTS, personal.list_playlist_items, account, ref.id)
            if entries is None:
                missing_playlists.add(ref.id)
                truncated.add(Source.PLAYLISTS)
                continue
            successful += 1
            playlist_entries.extend(entries.items)
            missing_videos.update(entries.unavailable_ids)
            ids = tuple(dict.fromkeys(item.video_id for item in entries.items))
            fetched.update(ids)
            if not ids:
                continue
            resolved = read(public.get_videos, ids)
            if resolved is None or resolved.coverage.unavailable_sources:
                missing_videos.update(ids)
                truncated.add(Source.PLAYLISTS)
            else:
                playlists.extend(resolved.items)
                missing_videos.update(set(ids) - {v.id for v in resolved.items})
                missing_videos.update(resolved.unavailable_ids)
                if (
                    resolved.coverage.truncated_sources
                    or resolved.unavailable_ids
                    or set(ids) - {v.id for v in resolved.items}
                ):
                    truncated.add(Source.PLAYLISTS)
        if missing_playlists and not successful and remaining:
            unavailable.add(Source.PLAYLISTS)

    # A source may be unavailable or truncated, never both under the shared contract.
    truncated -= unavailable
    return SourceSnapshot(
        account_id=account.account_id,
        likes=likes,
        subscriptions=subscriptions,
        playlists=tuple(playlists),
        playlist_entries=tuple(playlist_entries),
        fetched_video_ids=frozenset(fetched),
        unavailable_video_ids=frozenset(missing_videos),
        unavailable_channel_ids=frozenset(missing_channels),
        unavailable_playlist_ids=frozenset(missing_playlists),
        collection_item_count=MAX_PERSONAL_SOURCE_ITEMS - remaining,
        truncated_sources=frozenset(truncated),
        unavailable_sources=frozenset(unavailable),
        collected_at=max(timestamps) if timestamps else datetime.now(UTC),
    )
