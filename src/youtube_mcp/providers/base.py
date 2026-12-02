"""Provider signatures for the feature modules, the fake provider and the real provider.

Rules for every implementation:

- Methods are synchronous. The MCP SDK runs synchronous tools in worker threads, so
  implementations must be safe to call from several threads.
- Defined failures raise ``YouTubeMcpError``. Invalid arguments raise ``INVALID_INPUT``
  before any API call.
- ``max_results`` must be between 1 and the limit stated on the method or class.
- ID-listing methods return IDs only. Call ``get_videos`` or ``get_channels`` for metadata,
  so that a missing field always means YouTube did not supply it.
- Returned order is not a relevance score.
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from youtube_mcp.infrastructure.quota import QuotaReservation
from youtube_mcp.models import (
    AccountContext,
    Channel,
    Collected,
    PlaylistItem,
    PlaylistRef,
    Video,
    WriteResult,
)


class PublicReader(ABC):
    """Public reads. No account context or OAuth access is needed."""

    @abstractmethod
    def get_videos(self, video_ids: Sequence[str]) -> Collected[Video]:
        """Return metadata for 1 to MAX_PERSONAL_SOURCE_ITEMS canonical video IDs.

        Items follow request order without duplicates. IDs with no usable item are listed in
        ``unavailable_ids``; they do not raise an error.
        """

    @abstractmethod
    def get_channels(self, channel_ids: Sequence[str]) -> Collected[Channel]:
        """Return metadata for 1 to MAX_PERSONAL_SOURCE_ITEMS canonical channel IDs.

        Ordering and ``unavailable_ids`` follow ``get_videos``.
        """

    @abstractmethod
    def get_channel_by_handle(self, handle: str) -> Channel:
        """Resolve a handle, including its leading ``@``. Raise UNAVAILABLE_ITEM if not found."""

    @abstractmethod
    def search_video_ids(self, query: str, max_results: int) -> Collected[str]:
        """Return at most MAX_CANDIDATE_VIDEOS video IDs from one bounded search."""

    @abstractmethod
    def search_channel_ids(self, query: str, max_results: int) -> Collected[str]:
        """Return at most MAX_CANDIDATE_VIDEOS channel IDs from one bounded search."""

    @abstractmethod
    def list_upload_video_ids(self, uploads_playlist_id: str, max_results: int) -> Collected[str]:
        """Return at most MAX_CANDIDATE_VIDEOS video IDs from a channel's uploads playlist."""


class PersonalReader(ABC):
    """Authorised reads for one account. Unauthorised access makes no personal-data request.

    The caller keeps the combined total within MAX_PERSONAL_SOURCE_ITEMS; no single call
    may exceed it.
    """

    @abstractmethod
    def get_own_channel(self, account: AccountContext) -> Channel:
        """Return the account's own YouTube channel (``channels.list mine=true``).

        Raise CHANNEL_REQUIRED when the account has no channel, so a playlist workflow can
        stop before any write. Never cached: eligibility must be read fresh.
        """

    @abstractmethod
    def list_liked_videos(self, account: AccountContext, max_results: int) -> Collected[Video]:
        """Return liked videos. No like time is supplied."""

    @abstractmethod
    def list_subscribed_channel_ids(
        self, account: AccountContext, max_results: int
    ) -> Collected[str]:
        """Return the IDs of subscribed channels."""

    @abstractmethod
    def list_playlists(self, account: AccountContext, max_results: int) -> Collected[PlaylistRef]:
        """Return playlists owned by the account."""

    @abstractmethod
    def list_playlist_items(
        self, account: AccountContext, playlist_id: str, max_results: int
    ) -> Collected[PlaylistItem]:
        """Return the items of a playlist accessible to the account."""


class PlaylistWriter(ABC):
    """Low-level writes. Confirmation and recovery policy belong to the playlist module.

    Contract (docs/provider-writes-and-quota.md):

    - Steps run in order: access, input, reservation charge, request. A failure in the
      first three raises ``YouTubeMcpError`` and makes no request; nothing is charged for
      an access or input failure.
    - Once the request is made, the method returns a ``WriteResult`` instead of raising:
      ``SUCCEEDED`` with the remote ID, ``FAILED`` with the error YouTube reported, or
      ``UNCERTAIN`` when no answer arrived. Only read evidence or manual inspection can
      settle an uncertain write.
    - Every attempt is charged to ``reservation``, which must belong to ``account``.
    - These methods never retry. A caller that retries must have planned that attempt in
      its reservation.
    """

    @abstractmethod
    def create_playlist(
        self,
        account: AccountContext,
        title: str,
        description: str,
        privacy: str,
        *,
        reservation: QuotaReservation,
    ) -> WriteResult:
        """Create one empty playlist; a succeeded result carries the playlist ID.

        ``privacy`` is ``private``, ``unlisted`` or ``public``. Charges ``create_playlist``.
        """

    @abstractmethod
    def insert_playlist_item(
        self,
        account: AccountContext,
        playlist_id: str,
        video_id: str,
        position: int,
        *,
        reservation: QuotaReservation,
    ) -> WriteResult:
        """Insert one video at a zero-based position; success carries the playlist-item ID.

        Charges ``insert_playlist_item``.
        """


class YouTubeProvider(PublicReader, PersonalReader, PlaylistWriter):
    """Complete provider. Feature modules should depend on the narrowest interface they need."""
