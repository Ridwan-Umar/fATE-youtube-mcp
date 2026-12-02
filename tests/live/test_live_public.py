"""Live public-read checks against the YouTube Data API (TQ-5).

Skipped unless ``YOUTUBE_MCP_LIVE_TESTS=1`` and ``YOUTUBE_API_KEY`` are set, so the normal
offline suite and CI never touch the network. The scheduled ``live`` workflow sets both.

Every test draws on one fixed budget for the whole session: at most ``LIVE_UNIT_BUDGET``
YouTube units and ``LIVE_SEARCH_BUDGET`` search calls. A test that would overspend is refused
by the ledger before its first request. Reads only: no OAuth, no account data, no writes.
Results change as YouTube changes, so assertions check contracts, not exact rankings.
"""

import os

import pytest

from youtube_mcp.discovery.channels import ChannelDiscoveryService
from youtube_mcp.discovery.videos import VideoDiscoveryService
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.infrastructure.quota import SEARCH_CALL_COSTS, YOUTUBE_UNIT_COSTS, QuotaLedger

LIVE_UNIT_BUDGET = 40
LIVE_SEARCH_BUDGET = 3
VIDEO_ID = os.environ.get("YOUTUBE_MCP_LIVE_VIDEO_ID", "rfscVS0vtbw")
CHANNEL = os.environ.get("YOUTUBE_MCP_LIVE_CHANNEL", "@freecodecamp")
# Well-formed but never assigned; YouTube returns no item for it.
MISSING_VIDEO_ID = "fATEmissin0"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.environ.get("YOUTUBE_MCP_LIVE_TESTS") != "1" or not os.environ.get("YOUTUBE_API_KEY"),
        reason="live YouTube tests need YOUTUBE_MCP_LIVE_TESTS=1 and YOUTUBE_API_KEY",
    ),
]


@pytest.fixture(scope="module")
def ledgers():
    return (
        QuotaLedger(YOUTUBE_UNIT_COSTS, budget_units=LIVE_UNIT_BUDGET),
        QuotaLedger(SEARCH_CALL_COSTS, budget_units=LIVE_SEARCH_BUDGET),
    )


@pytest.fixture(scope="module")
def provider():
    from youtube_mcp.providers.youtube import GoogleServices, YouTubeApiProvider

    return YouTubeApiProvider(GoogleServices(api_key=os.environ["YOUTUBE_API_KEY"], auth=None))


@pytest.fixture
def videos(provider, ledgers):
    return VideoDiscoveryService(provider, *ledgers)


def test_summary_reports_metadata_and_its_limits(videos):
    summary = videos.get_video_summary(f"https://youtu.be/{VIDEO_ID}")

    assert summary.video.id == VIDEO_ID
    assert summary.video.title
    assert any("not watched" in line for line in summary.limitations)


def test_deleted_or_unknown_video_is_unavailable_item(videos):
    with pytest.raises(YouTubeMcpError) as caught:
        videos.get_video_summary(MISSING_VIDEO_ID)
    assert caught.value.info.category == ErrorCategory.UNAVAILABLE_ITEM


def test_similar_videos_are_ranked_bounded_and_exclude_the_seed(videos):
    result = videos.find_similar_videos(VIDEO_ID, limit=5, max_candidates=50)

    assert result.status == "ranked"
    assert 1 <= result.result_count <= 5
    ids = [item.video.id for item in result.items]
    assert VIDEO_ID not in ids and len(ids) == len(set(ids))
    scores = [item.score for item in result.items]
    assert scores == sorted(scores, reverse=True)
    assert all(0 < score <= 1 for score in scores)


def test_similar_channels_exclude_the_seed(provider, ledgers):
    service = ChannelDiscoveryService(provider, *ledgers)
    result = service.find_similar_channels(CHANNEL, limit=5, max_candidates=5, sample_size=3)

    assert result.status in {"ranked", "no_matches", "no_candidates"}
    assert result.seed.channel.id not in {item.channel.id for item in result.items}
    assert result.result_count <= 5


def test_the_session_stayed_inside_its_fixed_budget(ledgers):
    units, searches = ledgers
    assert units.status().spent_units <= LIVE_UNIT_BUDGET
    assert searches.status().spent_units <= LIVE_SEARCH_BUDGET
    assert units.status().open_reservations == 0
