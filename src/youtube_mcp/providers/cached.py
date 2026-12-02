"""A ``YouTubeProvider`` wrapper that caches selected reads in ``MetadataCache``.

Cached:

- ``get_videos`` and ``get_channels``, per ID, in the public scope. Only usable items are
  cached; unavailable IDs are asked for again.
- ``list_liked_videos`` and ``list_subscribed_channel_ids``, per account and limit, in that
  account's scope. A hit is returned only while the account context is authorised.

Never cached, because write reconciliation needs fresh reads: ``list_playlists`` and
``list_playlist_items``. Neither is ``get_own_channel``, the channel-eligibility check.
Searches and uploads are not cached either. Writes pass through.

A result built from cached entries reports the oldest entry's time as ``collected_at``.
"""

from collections.abc import Sequence

from youtube_mcp.infrastructure.cache import MetadataCache
from youtube_mcp.infrastructure.quota import QuotaReservation
from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Channel,
    Collected,
    Coverage,
    PlaylistItem,
    PlaylistRef,
    Source,
    Video,
    WriteResult,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.providers.common import check_ids, count_missing


class CachedProvider(YouTubeProvider):
    def __init__(self, inner: YouTubeProvider, cache: MetadataCache) -> None:
        self.inner = inner
        self.cache = cache

    # Cached public lookups

    def get_videos(self, video_ids: Sequence[str]) -> Collected[Video]:
        return self._lookup(video_ids, "video", Video, self.inner.get_videos, Source.VIDEO_LOOKUP)

    def get_channels(self, channel_ids: Sequence[str]) -> Collected[Channel]:
        return self._lookup(
            channel_ids, "channel", Channel, self.inner.get_channels, Source.CHANNEL_LOOKUP
        )

    def _lookup(self, requested, namespace, model, fetch, source):
        check_ids(requested)
        unique = list(dict.fromkeys(requested))
        found: dict[str, object] = {}
        times: list = []
        for item_id in unique:
            hit = self.cache.get(None, namespace, item_id)
            if hit is not None:
                found[item_id] = model.model_validate(hit[0])
                times.append(hit[1])
        missing = [item_id for item_id in unique if item_id not in found]
        unavailable: tuple[str, ...] = ()
        if missing:
            fetched = fetch(missing)
            for item in fetched.items:
                found[item.id] = item
                self.cache.put(None, namespace, item.id, item.model_dump(mode="json"))
            unavailable = fetched.unavailable_ids
            collected_at = fetched.coverage.collected_at
        else:
            collected_at = None
        items = [found[item_id] for item_id in unique if item_id in found]
        if times:
            oldest = _from_timestamp(min(times))
            collected_at = oldest if collected_at is None else min(oldest, collected_at)
        return Collected(
            items=tuple(items),
            unavailable_ids=unavailable,
            coverage=Coverage(
                source_counts={source: len(items)},
                missing_fields=count_missing(items),
                collected_at=collected_at,
            ),
        )

    # Cached personal listings

    def list_liked_videos(self, account: AccountContext, max_results: int) -> Collected[Video]:
        return self._listing(
            account,
            f"likes:{max_results}",
            Collected[Video],
            self.inner.list_liked_videos,
            max_results,
        )

    def list_subscribed_channel_ids(
        self, account: AccountContext, max_results: int
    ) -> Collected[str]:
        return self._listing(
            account,
            f"subscriptions:{max_results}",
            Collected[str],
            self.inner.list_subscribed_channel_ids,
            max_results,
        )

    def _listing(self, account, key, model, fetch, max_results):
        authorised = (
            isinstance(account, AccountContext) and account.access_state == AccessState.AUTHORISED
        )
        if not authorised or isinstance(max_results, bool) or not isinstance(max_results, int):
            return fetch(account, max_results)  # the inner provider raises the defined error
        hit = self.cache.get(account, "listing", key)
        if hit is not None:
            return model.model_validate(hit[0])
        result = fetch(account, max_results)
        self.cache.put(account, "listing", key, result.model_dump(mode="json"))
        return result

    # Pass-through

    def get_channel_by_handle(self, handle: str) -> Channel:
        return self.inner.get_channel_by_handle(handle)

    def get_own_channel(self, account: AccountContext) -> Channel:
        # Never cached: channel eligibility is checked fresh before every playlist write.
        return self.inner.get_own_channel(account)

    def search_video_ids(self, query: str, max_results: int) -> Collected[str]:
        return self.inner.search_video_ids(query, max_results)

    def search_channel_ids(self, query: str, max_results: int) -> Collected[str]:
        return self.inner.search_channel_ids(query, max_results)

    def list_upload_video_ids(self, uploads_playlist_id: str, max_results: int) -> Collected[str]:
        return self.inner.list_upload_video_ids(uploads_playlist_id, max_results)

    def list_playlists(self, account: AccountContext, max_results: int) -> Collected[PlaylistRef]:
        return self.inner.list_playlists(account, max_results)

    def list_playlist_items(
        self, account: AccountContext, playlist_id: str, max_results: int
    ) -> Collected[PlaylistItem]:
        return self.inner.list_playlist_items(account, playlist_id, max_results)

    def create_playlist(
        self,
        account: AccountContext,
        title: str,
        description: str,
        privacy: str,
        *,
        reservation: QuotaReservation,
    ) -> WriteResult:
        return self.inner.create_playlist(
            account, title, description, privacy, reservation=reservation
        )

    def insert_playlist_item(
        self,
        account: AccountContext,
        playlist_id: str,
        video_id: str,
        position: int,
        *,
        reservation: QuotaReservation,
    ) -> WriteResult:
        return self.inner.insert_playlist_item(
            account, playlist_id, video_id, position, reservation=reservation
        )


def _from_timestamp(value: float):
    from datetime import UTC, datetime

    return datetime.fromtimestamp(value, UTC)
