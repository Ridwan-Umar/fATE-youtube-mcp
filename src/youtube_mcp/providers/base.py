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

from youtube_mcp.models import (
    AccountContext,
    Channel,
    Collected,
    PlaylistItem,
    PlaylistRef,
    Video,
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

    These methods never retry automatically. Reporting of uncertain outcomes is still to be
    agreed with the playlist owner.
    """

    @abstractmethod
    def create_playlist(
        self, account: AccountContext, title: str, description: str, privacy: str
    ) -> str:
        """Create one empty playlist and return its ID."""

    @abstractmethod
    def insert_playlist_item(
        self, account: AccountContext, playlist_id: str, video_id: str, position: int
    ) -> str:
        """Insert one video at a zero-based position and return the playlist-item ID."""


class YouTubeProvider(PublicReader, PersonalReader, PlaylistWriter):
    """Complete provider. Feature modules should depend on the narrowest interface they need."""
