import pytest

from youtube_mcp.config import MAX_CANDIDATE_VIDEOS
from youtube_mcp.errors import ErrorCategory, YouTubeMcpError
from youtube_mcp.models import Availability, LiveStatus
from youtube_mcp.playlists.eligibility import filter_candidates


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"availability": Availability.UNAVAILABLE}, "unavailable"),
        ({"availability": Availability.UNKNOWN}, "unknown_availability"),
        ({"live_status": LiveStatus.LIVE}, "live_or_upcoming"),
        ({"live_status": LiveStatus.UPCOMING}, "live_or_upcoming"),
        ({"live_status": LiveStatus.UNKNOWN}, "unknown_live_status"),
        ({"duration_seconds": None}, "unknown_duration"),
        ({"duration_seconds": 1500}, "video_too_long"),
        (
            {"declared_audio_language": None, "title": "English Python lesson"},
            "unknown_audio_language",
        ),
        ({"declared_audio_language": "und"}, "unknown_audio_language"),
        ({"declared_audio_language": "en--US"}, "unknown_audio_language"),
        ({"declared_audio_language": "hi"}, "audio_language_mismatch"),
    ],
)
def test_hard_exclusions(constraints, video, changes, reason):
    eligible, excluded = filter_candidates(constraints, [video.model_copy(update=changes)])
    assert eligible == ()
    assert [(row.video_id, row.reason, row.count) for row in excluded] == [("one", reason, 1)]


def test_specific_language_and_unrestricted_audio(constraints, video):
    british = constraints.model_copy(update={"audio_language": "en-gb"})
    for declared in ("en", "en-US"):
        item = video.model_copy(update={"declared_audio_language": declared})
        assert filter_candidates(british, [item])[1][0].reason == "audio_language_mismatch"
    accepted = video.model_copy(update={"declared_audio_language": "en-GB"})
    assert filter_candidates(british, [accepted]) == ((accepted,), ())
    unrestricted = constraints.model_copy(update={"audio_language": None})
    unknown = video.model_copy(update={"declared_audio_language": None})
    assert filter_candidates(unrestricted, [unknown]) == ((unknown,), ())


def test_duplicate_conflicts_cannot_be_resolved_by_input_order(constraints, video):
    conflict = video.model_copy(update={"duration_seconds": None})
    other = video.model_copy(update={"id": "two"})
    rows = [other, video, other, conflict, video]
    eligible, excluded = filter_candidates(constraints, rows)
    assert filter_candidates(constraints, rows[::-1]) == (eligible, excluded)
    assert eligible == (other,)
    assert [(row.video_id, row.reason, row.count) for row in excluded] == [
        ("one", "duplicate", 2),
        ("one", "conflicting_metadata", 1),
        ("two", "duplicate", 1),
    ]


def test_seed_and_duration_bounds(constraints, video):
    seed = video.model_copy(update={"id": "seed"})
    request = constraints.model_copy(update={"seed": seed, "min_video_seconds": 1200})
    short = video.model_copy(update={"id": "short", "duration_seconds": 1199})
    eligible, excluded = filter_candidates(request, (seed, short, video))
    assert eligible == (video,)
    assert [(row.video_id, row.reason) for row in excluded] == [
        ("seed", "seed"),
        ("short", "video_too_short"),
    ]
    total = constraints.model_copy(update={"max_total_seconds": 1199})
    assert filter_candidates(total, (video,))[1][0].reason == "total_duration_limit"


def test_candidate_boundary_applies_before_deduplication(constraints, video):
    rows = [video] * MAX_CANDIDATE_VIDEOS
    eligible, excluded = filter_candidates(constraints, rows)
    assert eligible == (video,) and excluded[0].count == MAX_CANDIDATE_VIDEOS - 1
    for invalid in (rows + [video], "candidate", [None], [video.model_copy(update={"id": " id "})]):
        with pytest.raises(YouTubeMcpError) as exc:
            filter_candidates(constraints, invalid)
        assert exc.value.info.category == ErrorCategory.INVALID_INPUT
