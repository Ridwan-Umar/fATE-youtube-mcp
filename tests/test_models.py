from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from youtube_mcp.models import (
    AccessState,
    AccountContext,
    Availability,
    Channel,
    Collected,
    Coverage,
    LiveStatus,
    PlaylistItem,
    Source,
    Video,
)

COLLECTED_AT = datetime(2026, 11, 24, tzinfo=UTC)


def make_video(**overrides):
    values = {"id": "video-1", "title": "T", "channel_id": "ch-1", "channel_name": "C"}
    return Video(**(values | overrides))


def test_missing_video_values_stay_explicit():
    video = make_video()

    assert video.description is None
    assert video.tags is None
    assert video.category_id is None
    assert video.duration_seconds is None
    assert video.declared_audio_language is None
    assert video.availability is Availability.UNKNOWN
    assert video.live_status is LiveStatus.UNKNOWN


def test_empty_values_are_distinct_from_missing_values():
    assert make_video(description="").description == ""
    assert make_video(tags=()).tags == ()


@pytest.mark.parametrize("duration", [0, -1])
def test_known_duration_must_be_positive(duration):
    with pytest.raises(ValidationError):
        make_video(duration_seconds=duration)


def test_contracts_are_immutable_and_reject_unknown_fields():
    with pytest.raises(ValidationError):
        make_video().title = "changed"
    with pytest.raises(ValidationError):
        make_video(watch_time=10)


def test_account_context_rejects_credentials():
    with pytest.raises(ValidationError):
        AccountContext(
            account_id="account-a", access_state=AccessState.AUTHORISED, token="synthetic"
        )


def test_channel_without_description_or_uploads_is_valid():
    channel = Channel(id="ch-1", name="C")

    assert channel.description is None
    assert channel.uploads_playlist_id is None


def test_timestamps_require_a_time_zone():
    naive = datetime(2026, 11, 24)
    with pytest.raises(ValidationError):
        Coverage(source_counts={}, collected_at=naive)
    with pytest.raises(ValidationError):
        PlaylistItem(video_id="video-1", added_at=naive)


def test_coverage_rejects_contradictory_sources():
    with pytest.raises(ValidationError):
        Coverage(source_counts={}, truncated_sources={Source.SEARCH}, collected_at=COLLECTED_AT)
    with pytest.raises(ValidationError):
        Coverage(
            source_counts={Source.LIKES: 1},
            unavailable_sources={Source.LIKES},
            collected_at=COLLECTED_AT,
        )


def test_collected_result_survives_a_json_round_trip():
    result = Collected[Video](
        items=(make_video(tags=("a",), duration_seconds=90),),
        unavailable_ids=("video-2",),
        coverage=Coverage(
            source_counts={Source.VIDEO_LOOKUP: 1},
            truncated_sources={Source.VIDEO_LOOKUP},
            missing_fields={"description": 1},
            collected_at=COLLECTED_AT,
        ),
    )

    assert Collected[Video].model_validate_json(result.model_dump_json()) == result
