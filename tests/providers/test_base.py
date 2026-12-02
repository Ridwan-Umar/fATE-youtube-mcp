import pytest

from youtube_mcp.models import Channel
from youtube_mcp.providers.base import PublicReader, YouTubeProvider


class IncompleteReader(PublicReader):
    def get_channel_by_handle(self, handle):
        return Channel(id="ch-1", name=handle)


@pytest.mark.parametrize("provider", [IncompleteReader, YouTubeProvider])
def test_incomplete_implementation_cannot_be_created(provider):
    with pytest.raises(TypeError, match="get_videos"):
        provider()


def test_provider_declares_every_operation():
    assert YouTubeProvider.__abstractmethods__ == {
        "get_videos",
        "get_channels",
        "get_channel_by_handle",
        "search_video_ids",
        "search_channel_ids",
        "list_upload_video_ids",
        "get_own_channel",
        "list_liked_videos",
        "list_subscribed_channel_ids",
        "list_playlists",
        "list_playlist_items",
        "create_playlist",
        "insert_playlist_item",
    }
