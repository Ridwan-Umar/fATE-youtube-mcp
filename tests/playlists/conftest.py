import pytest

from youtube_mcp.models import Availability, LiveStatus, Video
from youtube_mcp.playlists.constraints import PlaylistConstraints


@pytest.fixture
def video():
    return Video(
        id="one",
        title="Python loops",
        channel_id="channel",
        channel_name="Fixture channel",
        duration_seconds=1200,
        declared_audio_language="en-US",
        availability=Availability.AVAILABLE,
        live_status=LiveStatus.NOT_LIVE,
    )


@pytest.fixture
def constraints():
    return PlaylistConstraints(
        topic="python", max_total_seconds=2400, max_video_seconds=1200, audio_language="en"
    )
