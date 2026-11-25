from datetime import UTC, datetime

import pytest

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS, MAX_PERSONAL_SOURCE_ITEMS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import Channel, Source, Video
from youtube_mcp.providers.fake import (
    CallOutcome,
    FakeListing,
    FakePublicData,
    FakeReadProvider,
)

PYTHON_CHANNEL = "UCAAAAAAAAAAAAAAAAAAAAAA"
UNAVAILABLE_CHANNEL = "UCBBBBBBBBBBBBBBBBBBBBBB"
EMPTY_CHANNEL = "UCCCCCCCCCCCCCCCCCCCCCCC"
PYTHON_UPLOADS = "UUAAAAAAAAAAAAAAAAAAAAAA"
BOUNDED_METHODS = ["search_video_ids", "search_channel_ids", "list_upload_video_ids"]


def assert_rejected(provider, call, category=ErrorCategory.INVALID_INPUT):
    with pytest.raises(YouTubeMcpError) as caught:
        call()
    assert caught.value.info.category == category
    assert provider.calls[-1].error_category == category


def test_videos_follow_request_order_without_duplicates(provider):
    result = provider.get_videos(["fATEvid0004", "fATEvid0001", "fATEvid0004"])

    assert [video.id for video in result.items] == ["fATEvid0004", "fATEvid0001"]
    assert result.unavailable_ids == ()
    assert result.coverage.source_counts == {Source.VIDEO_LOOKUP: 2}
    assert result.coverage.collected_at == datetime(2026, 11, 25, 12, tzinfo=UTC)


def test_unusable_videos_are_reported_once_without_an_error(provider):
    # Unknown ID, explicitly unavailable ID and a record marked unavailable.
    result = provider.get_videos(
        ["unknown", "fATEvid0007", "fATEvid0001", "fATEvid0010", "unknown"]
    )

    assert [video.id for video in result.items] == ["fATEvid0001"]
    assert result.unavailable_ids == ("unknown", "fATEvid0007", "fATEvid0010")
    assert result.coverage.source_counts == {Source.VIDEO_LOOKUP: 1}
    assert provider.calls[-1].outcome == CallOutcome.RETURNED


def test_a_lookup_with_no_usable_item_is_still_a_used_source(provider):
    result = provider.get_videos(["unknown"])

    assert result.items == ()
    assert result.coverage.source_counts == {Source.VIDEO_LOOKUP: 0}
    assert result.coverage.unavailable_sources == frozenset()


def test_missing_metadata_stays_missing_and_is_counted(provider):
    result = provider.get_videos(["fATEvid0001", "fATEvid0005", "fATEvid0006"])

    sparse, blank = result.items[1], result.items[2]
    assert (sparse.description, sparse.tags, sparse.duration_seconds) == (None, None, None)
    assert (blank.description, blank.tags) == ("", ())
    assert result.coverage.missing_fields == {
        "video_description": 1,
        "video_tags": 1,
        "video_category_id": 2,
        "video_duration_seconds": 1,
        "video_declared_audio_language": 1,
    }


def test_unknown_status_is_returned_as_unknown(provider):
    (video,) = provider.get_videos(["fATEvid0011"]).items
    assert (video.availability, video.live_status) == ("unknown", "unknown")


def test_channels_report_unavailable_ids_and_missing_fields(provider):
    result = provider.get_channels(
        [EMPTY_CHANNEL, UNAVAILABLE_CHANNEL, PYTHON_CHANNEL, "unknown", EMPTY_CHANNEL]
    )

    assert [channel.id for channel in result.items] == [EMPTY_CHANNEL, PYTHON_CHANNEL]
    assert result.unavailable_ids == (UNAVAILABLE_CHANNEL, "unknown")
    assert result.coverage.source_counts == {Source.CHANNEL_LOOKUP: 2}
    assert result.coverage.missing_fields == {
        "channel_description": 1,
        "channel_uploads_playlist_id": 1,
    }


def test_handle_resolves_to_a_channel(provider):
    assert provider.get_channel_by_handle("@python").id == PYTHON_CHANNEL


@pytest.mark.parametrize("handle", ["@missing", "@gone"])
def test_unresolved_handle_is_unavailable(provider, handle):
    assert_rejected(
        provider,
        lambda: provider.get_channel_by_handle(handle),
        ErrorCategory.UNAVAILABLE_ITEM,
    )
    assert provider.calls[-1].outcome == CallOutcome.UNAVAILABLE
    assert provider.calls[-1].request_made


@pytest.mark.parametrize("handle", ["", "  ", "python", "@", "@ ", None])
def test_malformed_handle_is_rejected_before_a_request(provider, handle):
    assert_rejected(provider, lambda: provider.get_channel_by_handle(handle))
    assert not provider.calls[-1].request_made


def test_video_search_returns_ids_in_configured_order(provider):
    result = provider.search_video_ids("python", 20)

    assert result.items == ("fATEvid0003", "fATEvid0002", "fATEvid0004")
    assert result.coverage.source_counts == {Source.SEARCH: 3}
    assert result.coverage.truncated_sources == frozenset()


def test_channel_search_is_separate_from_video_search(provider):
    assert provider.search_channel_ids("python", 20).items == (PYTHON_CHANNEL,)


def test_search_limit_reports_truncation(provider):
    result = provider.search_video_ids("python", 2)

    assert result.items == ("fATEvid0003", "fATEvid0002")
    assert result.coverage.source_counts == {Source.SEARCH: 2}
    assert result.coverage.truncated_sources == {Source.SEARCH}


def test_exact_limit_is_not_truncated(provider):
    assert provider.search_video_ids("python", 3).coverage.truncated_sources == frozenset()


def test_empty_search_differs_from_an_unconfigured_search(provider):
    empty = provider.search_video_ids("no matches", 5)
    assert empty.coverage.source_counts == {Source.SEARCH: 0}
    assert empty.coverage.unavailable_sources == frozenset()

    unconfigured = provider.search_video_ids("never configured", 5)
    assert unconfigured.items == ()
    assert unconfigured.coverage.source_counts == {}
    assert unconfigured.coverage.unavailable_sources == {Source.SEARCH}


def test_uploads_report_provider_side_truncation(provider):
    result = provider.list_upload_video_ids(PYTHON_UPLOADS, 50)

    assert result.items == ("fATEvid0001",)
    assert result.coverage.source_counts == {Source.UPLOADS: 1}
    assert result.coverage.truncated_sources == {Source.UPLOADS}


def test_unknown_uploads_playlist_is_unavailable(provider):
    assert_rejected(
        provider,
        lambda: provider.list_upload_video_ids("UUunknown", 5),
        ErrorCategory.UNAVAILABLE_ITEM,
    )


@pytest.mark.parametrize("method", BOUNDED_METHODS)
@pytest.mark.parametrize("limit", [0, -1, MAX_CANDIDATE_VIDEOS + 1, True, 1.0, "5", None])
def test_invalid_limit_is_rejected_before_a_request(provider, method, limit):
    assert_rejected(provider, lambda: getattr(provider, method)(PYTHON_UPLOADS, limit))
    assert provider.calls[-1].outcome == CallOutcome.INVALID_INPUT
    assert not provider.calls[-1].request_made


@pytest.mark.parametrize("method", BOUNDED_METHODS)
@pytest.mark.parametrize("limit", [1, MAX_CANDIDATE_VIDEOS])
def test_limit_boundaries_are_accepted(provider, method, limit):
    key = PYTHON_UPLOADS if method == "list_upload_video_ids" else "python"
    assert len(getattr(provider, method)(key, limit).items) >= 1


@pytest.mark.parametrize("method", BOUNDED_METHODS)
@pytest.mark.parametrize("text", ["", "   ", None])
def test_blank_reference_is_rejected(provider, method, text):
    assert_rejected(provider, lambda: getattr(provider, method)(text, 5))


@pytest.mark.parametrize("method", ["get_videos", "get_channels"])
@pytest.mark.parametrize(
    "ids",
    [
        [],
        ["x"] * (MAX_PERSONAL_SOURCE_ITEMS + 1),
        ["ok", " "],
        ["ok", None],
        "fATEvid0001",
        b"id",
        {"fATEvid0001"},
        None,
    ],
    ids=["none", "too-many", "blank", "not-text", "string", "bytes", "unordered", "missing"],
)
def test_invalid_ids_are_rejected_before_a_request(provider, method, ids):
    assert_rejected(provider, lambda: getattr(provider, method)(ids))
    assert not provider.calls[-1].request_made


@pytest.mark.parametrize("method", ["get_videos", "get_channels"])
def test_id_count_boundary_is_accepted(provider, method):
    ids = [f"id-{number}" for number in range(MAX_PERSONAL_SOURCE_ITEMS)]
    assert len(getattr(provider, method)(ids).unavailable_ids) == MAX_PERSONAL_SOURCE_ITEMS


def test_same_request_gives_the_same_result(provider):
    ids = ["fATEvid0005", "unknown", "fATEvid0001"]
    assert provider.get_videos(ids) == provider.get_videos(ids)


def test_log_keeps_the_arguments_originally_requested(provider):
    ids = ["fATEvid0001"]
    provider.get_videos(ids)
    ids.append("changed")

    (call,) = provider.calls
    assert call.method == "get_videos"
    assert call.arguments == (("fATEvid0001",),)
    assert call.account_id is None
    assert not call.personal_data_accessed


def test_later_configuration_changes_do_not_affect_the_provider():
    public = FakePublicData(video_searches={"topic": FakeListing(items=("one",))})
    provider = FakeReadProvider(collected_at=datetime(2026, 11, 25, tzinfo=UTC), public=public)
    public.video_searches["topic"] = FakeListing(items=("two",))

    assert provider.search_video_ids("topic", 5).items == ("one",)


def test_public_ids_must_be_unique():
    video = Video(id="v", title="t", channel_id="c", channel_name="n")
    channel = Channel(id="c", name="n")
    with pytest.raises(ValueError, match="only once"):
        FakePublicData(videos=(video, video))
    with pytest.raises(ValueError, match="only once"):
        FakePublicData(channels=(channel, channel))


def test_collection_time_needs_a_timezone():
    with pytest.raises(ValueError, match="timezone"):
        FakeReadProvider(collected_at=datetime(2026, 11, 25))
